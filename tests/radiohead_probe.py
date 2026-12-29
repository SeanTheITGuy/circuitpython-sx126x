import board
import busio
import microcontroller
import time

uid = microcontroller.cpu.uid.hex()

roles = {
    "64e833679ca4": "RECEIVER",
    "48ca433b8c18": "TRANSMITTER",
}

role = roles[uid]

print("RADIOHEAD COMPATIBILITY PROBE")
print("UID:", uid)
print("ROLE:", role)

spi = busio.SPI(
    board.LORA_SCK,
    MOSI=board.LORA_MOSI,
    MISO=board.LORA_MISO,
)

radio = None


def check(name, actual, expected):
    print("%s: %s" % (
        name,
        "PASS" if actual == expected else "FAIL",
    ))

    if actual != expected:
        print("Actual:", actual)
        print("Expected:", expected)
        raise RuntimeError("Test failed: " + name)


def transmitter():
    radio.node = 1
    radio.destination = 2
    radio.identifier = 42
    radio.flags = 0x03

    time.sleep(2)

    # Ordinary addressed packet.
    check(
        "Addressed send",
        radio.send(b"Hello"),
        True,
    )

    time.sleep(1)

    # Full header verification.
    check(
        "Header test send",
        radio.send(b"Header"),
        True,
    )

    time.sleep(1)

    # Receiver should ignore this packet.
    check(
        "Wrong destination send",
        radio.send(b"Ignore me", destination=99),
        True,
    )

    time.sleep(0.5)

    # Receiver should accept broadcast.
    check(
        "Broadcast send",
        radio.send(b"Broadcast", destination=255),
        True,
    )

    time.sleep(1)

    # Temporary header overrides.
    check(
        "Override send",
        radio.send(
            b"Override",
            node=7,
            identifier=99,
            flags=0x05,
        ),
        True,
    )

    check("Persistent node", radio.node, 1)
    check("Persistent destination", radio.destination, 2)
    check("Persistent identifier", radio.identifier, 42)
    check("Persistent flags", radio.flags, 3)

    time.sleep(1)

    # Maximum supported application payload.
    payload = bytes(range(251))

    check(
        "Maximum payload send",
        radio.send(payload),
        True,
    )

    time.sleep(1)

    check(
        "Keep listening send",
        radio.send(
            b"Listening",
            keep_listening=True,
        ),
        True,
    )

    check("Listening after TX", radio.listening, True)

    check(
        "Hardware RX mode",
        (radio.raw_radio.get_status() >> 4) & 7,
        5,
    )

    print("TRANSMITTER PROBE PASSED")


def receiver():
    radio.node = 2
    radio.destination = 1

    radio.listen()

    check(
        "Empty nonblocking receive",
        radio.receive(timeout=0),
        None,
    )

    check("Still listening", radio.listening, True)

    check(
        "Addressed payload",
        radio.receive(timeout=30),
        bytearray(b"Hello"),
    )

    check(
        "Complete RadioHead header",
        radio.receive(
            timeout=5,
            with_header=True,
        ),
        bytearray([2, 1, 42, 3]) + b"Header",
    )

    # Must ignore destination 99 and wait for broadcast.
    check(
        "Address filtering and broadcast",
        radio.receive(timeout=5),
        bytearray(b"Broadcast"),
    )

    check(
        "Temporary header overrides",
        radio.receive(
            timeout=5,
            with_header=True,
        ),
        bytearray([2, 7, 99, 5]) + b"Override",
    )

    check(
        "Maximum payload",
        radio.receive(timeout=5),
        bytearray(range(251)),
    )

    check(
        "Final payload",
        radio.receive(
            timeout=5,
            keep_listening=False,
        ),
        bytearray(b"Listening"),
    )

    check("Listening disabled", radio.listening, False)

    check(
        "Hardware standby mode",
        (radio.raw_radio.get_status() >> 4) & 7,
        2,
    )

    check("CRC errors", radio.crc_error_count, 0)

    print("Last RSSI:", radio.last_rssi)
    print("Last SNR:", radio.last_snr)

    print("RECEIVER PROBE PASSED")


try:
    radio = SX1262(
        spi,
        board.LORA_CS,
        board.LORA_RESET,
        915.0,
        busy=board.LORA_BUSY,
        dio1=board.LORA_DIO1,
    )

    # Exercise the new property setters over the air.
    radio.spreading_factor = 9
    radio.signal_bandwidth = 250000
    radio.coding_rate = 6
    radio.preamble_length = 16

    print("SF:", radio.spreading_factor)
    print("BW:", radio.signal_bandwidth)
    print("CR:", radio.coding_rate)
    print("Preamble:", radio.preamble_length)

    if role == "TRANSMITTER":
        transmitter()
    else:
        receiver()

    check(
        "Device errors",
        radio.raw_radio.get_device_errors(),
        0,
    )

finally:
    if radio is not None:
        radio.deinit()

    spi.deinit()
