import board
import busio
import digitalio
import microcontroller

print("SX1262 COMPATIBILITY PROBE")
print("UID:", microcontroller.cpu.uid.hex())

spi = busio.SPI(
    board.LORA_SCK,
    MOSI=board.LORA_MOSI,
    MISO=board.LORA_MISO,
)

# Deliberately use Adafruit-style DigitalInOut objects
# for CS and RESET, and raw pins for BUSY and DIO1.
cs = digitalio.DigitalInOut(board.LORA_CS)
reset = digitalio.DigitalInOut(board.LORA_RESET)

radio = None


def check(name, actual, expected):
    print("%s: %s (expected %s)" % (
        name, actual, expected
    ))

    if actual != expected:
        raise RuntimeError("Property test failed: " + name)


try:
    radio = SX1262(
        spi,
        cs,
        reset,
        915.0,
        busy=board.LORA_BUSY,
        dio1=board.LORA_DIO1,
    )

    print()
    print("===== DEFAULT PROPERTIES =====")

    check("Frequency", radio.frequency_mhz, 915.0)
    check("TX power", radio.tx_power, 0)
    check("SF", radio.spreading_factor, 7)
    check("Bandwidth", radio.signal_bandwidth, 125000)
    check("Coding rate", radio.coding_rate, 5)
    check("Preamble", radio.preamble_length, 8)
    check("CRC", radio.enable_crc, True)
    check("LDRO", radio.ldro, False)
    check("Receive timeout", radio.receive_timeout, 0.5)
    check("Transmit timeout", radio.xmit_timeout, 2.0)
    check("Node", radio.node, 255)
    check("Destination", radio.destination, 255)

    print()
    print("===== MODULATION PROPERTIES =====")

    radio.spreading_factor = 12
    check("SF", radio.spreading_factor, 12)
    check("LDRO", radio.ldro, True)

    radio.signal_bandwidth = 500000
    check("Bandwidth", radio.signal_bandwidth, 500000)
    check("LDRO", radio.ldro, False)

    radio.signal_bandwidth = 100000
    check("Bandwidth rounding", radio.signal_bandwidth, 125000)
    check("LDRO", radio.ldro, True)

    radio.spreading_factor = 7
    check("LDRO", radio.ldro, False)

    radio.coding_rate = 8
    check("Coding rate", radio.coding_rate, 8)

    radio.coding_rate = 5
    check("Coding rate", radio.coding_rate, 5)

    print()
    print("===== PACKET PROPERTIES =====")

    radio.preamble_length = 16
    check("Preamble", radio.preamble_length, 16)

    radio.enable_crc = False
    check("CRC", radio.enable_crc, False)

    radio.enable_crc = True
    check("CRC", radio.enable_crc, True)

    radio.preamble_length = 8

    print()
    print("===== FREQUENCY =====")

    radio.frequency_mhz = 916.0
    check("Frequency", radio.frequency_mhz, 916.0)

    radio.frequency_mhz = 915.0
    check("Frequency", radio.frequency_mhz, 915.0)

    print()
    print("===== RADIO STATE =====")

    radio.listen()

    check("Listening", radio.listening, True)
    check(
        "Hardware mode",
        (radio.raw_radio.get_status() >> 4) & 7,
        5,
    )

    radio.spreading_factor = 9

    check("SF", radio.spreading_factor, 9)
    check("Still listening", radio.listening, True)
    check(
        "Hardware mode",
        (radio.raw_radio.get_status() >> 4) & 7,
        5,
    )

    radio.idle()

    check("Listening", radio.listening, False)
    check(
        "Hardware mode",
        (radio.raw_radio.get_status() >> 4) & 7,
        2,
    )

    check(
        "Device errors",
        radio.raw_radio.get_device_errors(),
        0,
    )

    radio.deinit()
    radio = None

    print()
    print("===== GPIO OWNERSHIP =====")

    check("External CS accessible", cs.value, True)
    check("External RESET accessible", reset.value, True)

    print()
    print("COMPATIBILITY PROBE PASSED")

finally:
    if radio is not None:
        radio.deinit()

    cs.deinit()
    reset.deinit()
    spi.deinit()
