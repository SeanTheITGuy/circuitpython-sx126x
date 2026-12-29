import board
import busio
import microcontroller
import time

print("PA CLAMP ERRATA PROBE")
print("UID:", microcontroller.cpu.uid.hex())

spi = busio.SPI(
    board.LORA_SCK,
    MOSI=board.LORA_MOSI,
    MISO=board.LORA_MISO,
)

radio = None

REGISTER = 0x08D8
MASK = 0x1E


def check(name, condition):
    print("%s: %s" % (
        name,
        "PASS" if condition else "FAIL",
    ))

    if not condition:
        raise RuntimeError("Test failed: " + name)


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
    print("===== AUTOMATIC INITIALIZATION =====")

    initial = raw.read_register(REGISTER)[0]

    print("PA clamp: 0x%02X" % initial)

    check(
        "Clamp workaround applied",
        (initial & MASK) == MASK,
    )

    print()
    print("===== RESET AND MANUAL CONFIGURATION =====")

    raw.reset()
    raw.standby()

    before = raw.read_register(REGISTER)[0]

    result = raw.configure_tx_clamp()

    after = raw.read_register(REGISTER)[0]

    print("PA clamp: 0x%02X -> 0x%02X" % (before, after))

    check(
        "Expected register value",
        after == (before | MASK),
    )

    check(
        "Returned value matches hardware",
        result == after,
    )

    check(
        "Unrelated bits preserved",
        (before & 0xE1) == (after & 0xE1),
    )

    raw.configure_tx_clamp()

    check(
        "Repeated configuration is idempotent",
        raw.read_register(REGISTER)[0] == after,
    )

    print()
    print("===== RECONFIGURATION =====")

    raw.configure_lora(
        frequency=915.0,
        power=0,
    )

    check(
        "Clamp restored after reset",
        (raw.read_register(REGISTER)[0] & MASK) == MASK,
    )

    print()
    print("===== WARM SLEEP RETENTION =====")

    for cycle in range(5):
        before = raw.read_register(REGISTER)[0]

        radio.sleep()
        time.sleep(0.25)
        radio.wakeup()

        after = raw.read_register(REGISTER)[0]

        print(
            "Cycle %d: 0x%02X -> 0x%02X"
            % (cycle + 1, before, after)
        )

        check(
            "PA clamp retained",
            (after & MASK) == MASK,
        )

        check(
            "Device errors",
            raw.get_device_errors() == 0,
        )

    print()
    print("PA CLAMP ERRATA PROBE PASSED")

finally:
    if radio is not None:
        radio.deinit()

    spi.deinit()
