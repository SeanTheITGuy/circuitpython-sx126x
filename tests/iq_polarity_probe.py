import board
import busio
import microcontroller
import time

print("IQ POLARITY ERRATA PROBE")
print("UID:", microcontroller.cpu.uid.hex())

spi = busio.SPI(
    board.LORA_SCK,
    MOSI=board.LORA_MOSI,
    MISO=board.LORA_MISO,
)

REGISTER = 0x0736
MASK = 0x04

radio = None


def check(name, condition):
    print("%s: %s" % (
        name,
        "PASS" if condition else "FAIL",
    ))

    if not condition:
        raise RuntimeError("Test failed: " + name)


def make_radio(invert=False):
    return SX1262(
        spi,
        board.LORA_CS,
        board.LORA_RESET,
        915.0,
        busy=board.LORA_BUSY,
        dio1=board.LORA_DIO1,
        invert_iq=invert,
    )


def test_polarity(invert):
    before = raw.read_register(REGISTER)[0]

    radio.invert_iq = invert

    after = raw.read_register(REGISTER)[0]

    print(
        "IQ %s: 0x%02X -> 0x%02X"
        % (
            "INVERTED" if invert else "STANDARD",
            before,
            after,
        )
    )

    expected = 0 if invert else MASK

    check(
        "IQ polarity bit",
        (after & MASK) == expected,
    )

    check(
        "Unrelated bits preserved",
        (before & 0xFB) == (after & 0xFB),
    )

    check(
        "Property readback",
        radio.invert_iq == invert,
    )


try:
    radio = make_radio()
    raw = radio.raw_radio

    print()
    print("===== DEFAULT CONFIGURATION =====")

    check("Standard IQ default", not radio.invert_iq)

    check(
        "Standard IQ register",
        (raw.read_register(REGISTER)[0] & MASK) == MASK,
    )

    print()
    print("===== POLARITY TRANSITIONS =====")

    for invert in (True, False, True, False, True, False):
        test_polarity(invert)

    print()
    print("===== PACKET PARAMETER UPDATES =====")

    for invert in (True, False):
        test_polarity(invert)

        for length in (1, 32, 128, 255):
            raw.set_packet_params(length)

            expected = 0 if invert else MASK

            check(
                "Payload length %d" % length,
                (raw.read_register(REGISTER)[0] & MASK)
                == expected,
            )

    print()
    print("===== CONTINUOUS RX =====")

    radio.listen()

    for invert in (True, False):
        radio.invert_iq = invert

        check("Listening state preserved", radio.listening)

        check(
            "Hardware RX mode",
            ((raw.get_status() >> 4) & 7) == 5,
        )

        expected = 0 if invert else MASK

        check(
            "IQ polarity in RX",
            (raw.read_register(REGISTER)[0] & MASK)
            == expected,
        )

    radio.idle()

    print()
    print("===== WARM SLEEP RETENTION =====")

    for cycle in range(10):
        invert = cycle % 2 == 0

        radio.invert_iq = invert

        before = raw.read_register(REGISTER)[0]

        radio.sleep()
        time.sleep(0.25)
        radio.wakeup()

        after = raw.read_register(REGISTER)[0]

        print(
            "Cycle %02d | %s | 0x%02X -> 0x%02X"
            % (
                cycle + 1,
                "INVERTED" if invert else "STANDARD",
                before,
                after,
            )
        )

        expected = 0 if invert else MASK

        check(
            "IQ polarity retained",
            (after & MASK) == expected,
        )

        check(
            "Device errors",
            raw.get_device_errors() == 0,
        )

    print()
    print("===== INVERTED CONSTRUCTOR =====")

    radio.deinit()
    radio = None

    radio = make_radio(invert=True)
    raw = radio.raw_radio

    check("Constructor property", radio.invert_iq)

    check(
        "Constructor register",
        (raw.read_register(REGISTER)[0] & MASK) == 0,
    )

    check(
        "Final device errors",
        raw.get_device_errors() == 0,
    )

    print()
    print("IQ POLARITY ERRATA PROBE PASSED")

finally:
    if radio is not None:
        radio.deinit()

    spi.deinit()
