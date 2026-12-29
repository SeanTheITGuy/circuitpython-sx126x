import board
import busio
import microcontroller
import time

print("SLEEP/WAKE PROBE")
print("UID:", microcontroller.cpu.uid.hex())

spi = busio.SPI(
    board.LORA_SCK,
    MOSI=board.LORA_MOSI,
    MISO=board.LORA_MISO,
)

radio = None


def check(name, actual, expected):
    passed = actual == expected

    print("%s: %s" % (
        name, "PASS" if passed else "FAIL"
    ))

    if not passed:
        print("Actual:", actual)
        print("Expected:", expected)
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

    # Use nondefault configuration.
    radio.spreading_factor = 9
    radio.signal_bandwidth = 250000
    radio.coding_rate = 6
    radio.preamble_length = 16

    # Read actual hardware registers.
    sync_word = raw.read_register(0x0740, 2)

    check("Initially awake", radio.sleeping, False)

    print()
    print("===== EXPLICIT SLEEP/WAKE =====")

    radio.listen()

    check("Initially listening", radio.listening, True)

    radio.sleep()

    check("Sleeping", radio.sleeping, True)
    check("Listening stopped", radio.listening, False)
    check("Physical BUSY high", raw.busy.value, True)

    time.sleep(2)

    check("Still sleeping", radio.sleeping, True)
    check("BUSY remains high", raw.busy.value, True)

    # Calling sleep again should not wake the chip.
    radio.sleep()

    check("Repeated sleep", radio.sleeping, True)
    check("BUSY remains high", raw.busy.value, True)

    started = time.monotonic()

    radio.wakeup()

    elapsed = time.monotonic() - started

    print("Wakeup: %.3f ms" % (elapsed * 1000))

    check("Awake", radio.sleeping, False)
    check("BUSY low", raw.busy.value, False)

    check(
        "Hardware standby mode",
        (raw.get_status() >> 4) & 7,
        2,
    )

    check(
        "LoRa packet type retained",
        raw.get_packet_type(),
        1,
    )

    check(
        "Sync word retained",
        raw.read_register(0x0740, 2),
        sync_word,
    )

    check("Device errors", raw.get_device_errors(), 0)

    raw.standby(raw.STDBY_XOSC)

    check(
        "Oscillator startup after wakeup",
        (raw.get_status() >> 4) & 7,
        3,
    )

    check(
        "Oscillator startup errors",
        raw.get_device_errors(),
        0,
    )

    raw.standby()

    print()
    print("===== AUTOMATIC WAKEUP =====")

    radio.sleep()
    time.sleep(0.1)

    # A normal operation should wake the radio.
    radio.listen()

    check("Automatically awake", radio.sleeping, False)
    check("Listening", radio.listening, True)

    check(
        "Hardware RX mode",
        (raw.get_status() >> 4) & 7,
        5,
    )

    print()
    print("===== REPEATED SLEEP CYCLES =====")

    for cycle in range(1, 21):
        radio.sleep()

        check(
            "Cycle %02d sleep" % cycle,
            raw.busy.value,
            True,
        )

        time.sleep(0.05)

        # Normal standby command triggers wakeup.
        radio.idle()

        check(
            "Cycle %02d wake" % cycle,
            radio.sleeping,
            False,
        )

        check(
            "Cycle %02d standby" % cycle,
            (raw.get_status() >> 4) & 7,
            2,
        )

        check(
            "Cycle %02d device errors" % cycle,
            raw.get_device_errors(),
            0,
        )

    print(
        "Transient wakeup XOSC errors handled:",
        raw.wakeup_xosc_error_count,
    )

    check("Final device errors", raw.get_device_errors(), 0)

    print("SLEEP/WAKE PROBE PASSED")

finally:
    if radio is not None:
        radio.deinit()

    spi.deinit()
