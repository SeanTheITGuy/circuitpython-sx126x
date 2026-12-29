import board
import busio
import microcontroller
import time

print("SILICON ERRATA BASELINE")
print("UID:", microcontroller.cpu.uid.hex())

spi = busio.SPI(
    board.LORA_SCK,
    MOSI=board.LORA_MOSI,
    MISO=board.LORA_MISO,
)

radio = None

REGISTERS = (
    (0x0736, "IQ polarity"),
    (0x0889, "TX modulation"),
    (0x08D8, "TX clamp"),
    (0x0902, "RTC control"),
    (0x0944, "Event clear"),
)


def dump_registers(label):
    print()
    print("===== %s =====" % label)

    for address, name in REGISTERS:
        value = raw.read_register(address, 1)[0]

        print(
            "0x%04X %-16s 0x%02X %s"
            % (
                address,
                name,
                value,
                "{:08b}".format(value),
            )
        )

    print("Device errors: 0x%04X" % raw.get_device_errors())


try:
    radio = SX1262(
        spi,
        board.LORA_CS,
        board.LORA_RESET,
        915.0,
        busy=board.LORA_BUSY,
        dio1=board.LORA_DIO1,
    )

    raw = radio.raw_radio

    dump_registers("INITIAL CONFIGURATION")

    for bandwidth in (125000, 250000, 500000, 125000):
        radio.signal_bandwidth = bandwidth

        dump_registers(
            "BANDWIDTH %d Hz" % bandwidth
        )

    print()
    print("Testing timed reception")

    packet = raw.receive(timeout=0.25)

    print("Received:", packet)

    dump_registers("AFTER TIMED RX")

    radio.sleep()
    time.sleep(0.5)
    radio.wakeup()

    dump_registers("AFTER WARM SLEEP")

    print()
    print("ERRATA BASELINE COMPLETE")

finally:
    if radio is not None:
        radio.deinit()

    spi.deinit()
