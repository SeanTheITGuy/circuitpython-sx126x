import board
import busio
import microcontroller
import time

print("REGISTER RETENTION PROBE")
print("UID:", microcontroller.cpu.uid.hex())

spi = busio.SPI(
    board.LORA_SCK,
    MOSI=board.LORA_MOSI,
    MISO=board.LORA_MISO,
)

radio = None

EXPECTED = (0x08AC, 0x0889, 0x0736)
TABLE = 0x029F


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

    check(
        "Automatic retention initialization",
        raw.get_retention_registers() == EXPECTED,
    )

    # Reset to exercise the retention helpers independently.
    raw.reset()
    raw.standby()

    print()
    print("===== INITIALIZATION =====")

    before = raw.read_register(TABLE, 9)

    print("Original table:", before.hex())

    check(
        "Initially empty",
        raw.get_retention_registers() == (),
    )

    result = raw.init_retention_list()

    after = raw.read_register(TABLE, 9)

    print("Configured table:", after.hex())

    check("Returned addresses", result == EXPECTED)

    check(
        "Hardware readback",
        raw.get_retention_registers() == EXPECTED,
    )

    check(
        "Unused bytes preserved",
        before[7:] == after[7:],
    )

    print()
    print("===== DUPLICATE HANDLING =====")

    raw.init_retention_list()

    check(
        "Repeated initialization",
        raw.read_register(TABLE, 9) == after,
    )

    raw.add_retention_registers(
        0x0889,
        0x0736,
        0x0889,
    )

    check(
        "Duplicate entries ignored",
        raw.read_register(TABLE, 9) == after,
    )

    print()
    print("===== CAPACITY HANDLING =====")

    rejected = False

    try:
        raw.add_retention_registers(
            0x08D8,
            0x0740,
        )
    except RuntimeError as exc:
        print("Expected exception:", exc)
        rejected = True

    check("Capacity overflow rejected", rejected)

    check(
        "No partial table modification",
        raw.read_register(TABLE, 9) == after,
    )

    print()
    print("===== WARM SLEEP RETENTION =====")

    # Restore complete radio configuration after the reset.
    raw.configure_lora(frequency=915.0, power=0)

    after = raw.read_register(TABLE, 9)

    check(
        "Retention restored after reconfiguration",
        raw.get_retention_registers() == EXPECTED,
    )

    for cycle in range(10):
        bandwidth = 500000 if cycle % 2 == 0 else 125000

        radio.signal_bandwidth = bandwidth

        mod_before = raw.read_register(0x0889)[0]
        iq_before = raw.read_register(0x0736)[0]
        gain_before = raw.read_register(0x08AC)[0]

        radio.sleep()
        time.sleep(0.25)
        radio.wakeup()

        mod_after = raw.read_register(0x0889)[0]
        iq_after = raw.read_register(0x0736)[0]
        gain_after = raw.read_register(0x08AC)[0]

        print()
        print(
            "Cycle %02d | BW %d Hz | TX modulation 0x%02X -> 0x%02X"
            % (
                cycle + 1,
                bandwidth,
                mod_before,
                mod_after,
            )
        )

        expected_bit = 0 if bandwidth == 500000 else 4

        check(
            "Modulation workaround retained",
            (mod_after & 4) == expected_bit,
        )

        check(
            "IQ polarity retained",
            (iq_before & 4) == (iq_after & 4),
        )

        check(
            "RX gain retained",
            gain_before == gain_after,
        )

        check(
            "Retention table intact",
            raw.read_register(TABLE, 9) == after,
        )

        check(
            "Device errors",
            raw.get_device_errors() == 0,
        )

    print()
    print("REGISTER RETENTION PROBE PASSED")

finally:
    if radio is not None:
        radio.deinit()

    spi.deinit()
