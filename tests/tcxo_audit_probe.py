import board
import busio
import microcontroller
import time

print("TCXO CONFIGURATION AUDIT")
print("UID:", microcontroller.cpu.uid.hex())

spi = busio.SPI(
    board.LORA_SCK,
    MOSI=board.LORA_MOSI,
    MISO=board.LORA_MISO,
)

radio = None


def check(name, condition):
    print("%s: %s" % (
        name,
        "PASS" if condition else "FAIL",
    ))

    if not condition:
        raise RuntimeError("Test failed: " + name)


def check_errors():
    errors = radio.get_device_errors()

    print("Device errors: 0x%04X" % errors)

    check("No device errors", errors == 0)


try:
    radio = SX126x(
        spi=spi,
        cs=board.LORA_CS,
        reset=board.LORA_RESET,
        busy=board.LORA_BUSY,
        dio1=board.LORA_DIO1,
    )

    profiles = (
        (1.6, 10),
        (1.6, 5),
        (1.8, 10),
        (1.8, 5),
    )

    for voltage, delay in profiles:
        print()
        print("===== TCXO %.1f V / %d ms =====" % (
            voltage, delay,
        ))

        radio.reset()
        radio.standby()

        radio.set_tcxo(voltage, delay_ms=delay)
        radio.clear_device_errors()

        radio.set_packet_type(radio.PACKET_TYPE_LORA)
        radio.calibrate()
        radio.calibrate_image(915)
        radio.set_frequency(915)

        check_errors()

        print("Oscillator startup tests:")

        for cycle in range(5):
            radio.standby()
            time.sleep(0.1)

            started = time.monotonic()

            radio.standby(radio.STDBY_XOSC)

            elapsed = time.monotonic() - started

            print(
                "Cycle %d: %.3f ms"
                % (cycle + 1, elapsed * 1000)
            )

            check(
                "XOSC standby",
                ((radio.get_status() >> 4) & 7) == 3,
            )

            check_errors()

        radio.standby()

        print("Warm sleep tests:")

        before = radio.wakeup_xosc_error_count

        for cycle in range(5):
            radio.sleep()
            time.sleep(0.25)
            radio.wakeup()

            radio.standby(radio.STDBY_XOSC)

            check(
                "XOSC after wakeup",
                ((radio.get_status() >> 4) & 7) == 3,
            )

            check_errors()

            radio.standby()

        print(
            "Transient wakeup XOSC errors handled: %d"
            % (radio.wakeup_xosc_error_count - before)
        )

    print()
    print("TCXO CONFIGURATION AUDIT PASSED")

finally:
    if radio is not None:
        radio.deinit()

    spi.deinit()
