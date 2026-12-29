import board
import busio
import microcontroller
import time

uid = microcontroller.cpu.uid.hex()

roles = {
    "64e833679ca4": "RX",
    "48ca433b8c18": "TX",
}

role = roles[uid]

print("PACKET PROBE")
print("UID:", uid)
print("ROLE:", role)

spi = busio.SPI(
    board.LORA_SCK,
    MOSI=board.LORA_MOSI,
    MISO=board.LORA_MISO,
)

radio = None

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

    print("Radio configured")
    print("Errors: 0x%04X" % radio.get_device_errors())

    if role == "RX":
        received = 0
        deadline = time.monotonic() + 60

        print("Listening...")

        while time.monotonic() < deadline:
            packet = radio.receive(timeout=5)

            if packet is None:
                continue

            payload, rssi, snr = packet
            received += 1

            print(
                "RX:", payload,
                "RSSI:", rssi,
                "SNR:", snr,
            )

            if received >= 5:
                break

        print("TOTAL RECEIVED:", received)

        if received:
            print("RX PROBE PASSED")
        else:
            print("RX PROBE FAILED")

    else:
        time.sleep(3)

        for seq in range(1, 6):
            payload = ("Hello LoRa %d" % seq).encode()
            irq = radio.send(payload)

            print(
                "TX:", payload,
                "IRQ: 0x%04X" % irq,
            )

            time.sleep(2)

        print("TX PROBE PASSED")

finally:
    if radio is not None:
        try:
            radio.standby()
        finally:
            radio.deinit()

    spi.deinit()
