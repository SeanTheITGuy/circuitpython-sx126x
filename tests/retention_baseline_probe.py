import board
import busio
import microcontroller
import time

print("RETENTION LIST BASELINE")
print("UID:", microcontroller.cpu.uid.hex())

spi = busio.SPI(
    board.LORA_SCK,
    MOSI=board.LORA_MOSI,
    MISO=board.LORA_MISO,
)

radio = None


def dump_retention(label):
    data = raw.read_register(0x029F, 9)

    print()
    print("===== %s =====" % label)
    print("Raw table:", data.hex())
    print("Register count:", data[0])

    if data[0] > 4:
        raise RuntimeError("Invalid retention count")

    for i in range(data[0]):
        offset = 1 + i * 2
        address = (data[offset] << 8) | data[offset + 1]

        print("Slot %d: 0x%04X" % (i + 1, address))

    print("RX gain: 0x%02X" % raw.read_register(0x08AC)[0])
    print("TX modulation: 0x%02X" % raw.read_register(0x0889)[0])
    print("IQ polarity: 0x%02X" % raw.read_register(0x0736)[0])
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

    dump_retention("INITIAL CONFIGURATION")

    radio.signal_bandwidth = 500000

    dump_retention("500 KHZ CONFIGURATION")

    radio.sleep()
    time.sleep(0.5)
    radio.wakeup()

    dump_retention("AFTER WARM SLEEP")

    print()
    print("RETENTION BASELINE COMPLETE")

finally:
    if radio is not None:
        radio.deinit()

    spi.deinit()
