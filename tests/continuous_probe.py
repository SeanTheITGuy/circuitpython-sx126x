import board
import busio
import microcontroller
import time
import struct

COUNT = 20
INTERVAL = 0.5

uid = microcontroller.cpu.uid.hex()

roles = {
    "64e833679ca4": "RECEIVER",
    "48ca433b8c18": "TRANSMITTER",
}

role = roles[uid]

print("CONTINUOUS RX PROBE")
print("UID:", uid)
print("ROLE:", role)

spi = busio.SPI(
    board.LORA_SCK,
    MOSI=board.LORA_MOSI,
    MISO=board.LORA_MISO,
)

radio = None


def transmitter():
    time.sleep(3)

    for seq in range(1, COUNT + 1):
        radio.send(struct.pack(">H", seq))

        print("TX %03d" % seq)

        time.sleep(INTERVAL)

    print("TRANSMITTER PROBE PASSED")


def receiver():
    received = 0
    seen = set()
    work_cycles = 0

    radio.listen()

    print("Continuous RX enabled")
    print("Status: 0x%02X" % radio.get_status())

    started = time.monotonic()
    deadline = started + 60

    while time.monotonic() < deadline:
        packet = radio.poll_receive()

        if packet is not None:
            payload, rssi, snr = packet

            if len(payload) == 2:
                seq = struct.unpack(">H", payload)[0]

                if 1 <= seq <= COUNT:
                    received += 1
                    seen.add(seq)

                    print(
                        "RX %03d | RSSI %6.1f SNR %5.2f"
                        % (seq, rssi, snr)
                    )

        # Simulate unrelated application work.
        work_cycles += 1

        if len(seen) == COUNT:
            break

        time.sleep(0.005)

    elapsed = time.monotonic() - started
    status = radio.get_status()
    mode = (status >> 4) & 0x07

    print()
    print("===== SUMMARY =====")
    print("Received:", received)
    print("Unique sequences:", len(seen))
    print("Duplicates:", received - len(seen))
    print("Application work cycles:", work_cycles)
    print("Elapsed: %.2f seconds" % elapsed)
    print("CRC errors:", radio.crc_error_count)
    print("Header errors:", radio.header_error_count)
    print("Listening:", radio.listening)
    print("Final radio mode:", mode)

    if (
        len(seen) == COUNT
        and received == COUNT
        and radio.listening
        and mode == 5
        and radio.crc_error_count == 0
        and radio.header_error_count == 0
    ):
        print("CONTINUOUS RX PROBE PASSED")
    else:
        print("CONTINUOUS RX PROBE FAILED")


try:
    radio = SX126x(
        spi=spi,
        cs=board.LORA_CS,
        reset=board.LORA_RESET,
        busy=board.LORA_BUSY,
        dio1=board.LORA_DIO1,
    )

    radio.configure_lora(
        frequency=915,
        power=0,
    )

    if role == "TRANSMITTER":
        transmitter()
    else:
        receiver()

    print("Final errors: 0x%04X" %
          radio.get_device_errors())

finally:
    if radio is not None:
        try:
            radio.idle()
        finally:
            radio.deinit()

    spi.deinit()
