import board
import busio
import microcontroller
import time

print("TX MODULATION ERRATA PROBE")
print("UID:", microcontroller.cpu.uid.hex())

spi = busio.SPI(
    board.LORA_SCK,
    MOSI=board.LORA_MOSI,
    MISO=board.LORA_MISO,
)

radio = None

REGISTER = 0x0889
MASK = 0x04


def check(name, condition):
    print("%s: %s" % (
        name,
        "PASS" if condition else "FAIL",
    ))

    if not condition:
        raise RuntimeError("Test failed: " + name)


def test_bandwidth(bandwidth):
    before = raw.read_register(REGISTER, 1)[0]

    radio.signal_bandwidth = bandwidth

    after = raw.read_register(REGISTER, 1)[0]

    expected = 0 if bandwidth == 500000 else MASK

    print(
        "BW %6d Hz: 0x%02X -> 0x%02X"
        % (bandwidth, before, after)
    )

    check(
        "Modulation bit",
        (after & MASK) == expected,
    )

    check(
        "Unrelated bits preserved",
        (before & 0xFB) == (after & 0xFB),
    )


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

    print()
    print("===== ALL BANDWIDTHS =====")

    for bandwidth in radio.bw_bins:
        test_bandwidth(bandwidth)

    print()
    print("===== REPEATED TRANSITIONS =====")

    for bandwidth in (
        125000,
        500000,
        250000,
        500000,
        125000,
        500000,
    ):
        test_bandwidth(bandwidth)

    print()
    print("===== WARM SLEEP RETENTION =====")

    for bandwidth in (500000, 125000):
        test_bandwidth(bandwidth)

        before = raw.read_register(REGISTER, 1)[0]

        radio.sleep()
        time.sleep(0.5)
        radio.wakeup()

        after = raw.read_register(REGISTER, 1)[0]

        print(
            "BW %d Hz sleep: 0x%02X -> 0x%02X"
            % (bandwidth, before, after)
        )

        check(
            "Modulation workaround bit retained",
            (before & MASK) == (after & MASK),
        )

    check(
        "Final device errors",
        raw.get_device_errors() == 0,
    )

    print("TX MODULATION ERRATA PROBE PASSED")

finally:
    if radio is not None:
        radio.deinit()

    spi.deinit()
