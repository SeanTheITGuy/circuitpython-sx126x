import board
import busio
import microcontroller
import time

print("SLEEP OSCILLATOR DIAGNOSTICS")
print("UID:", microcontroller.cpu.uid.hex())

spi = busio.SPI(
    board.LORA_SCK,
    MOSI=board.LORA_MOSI,
    MISO=board.LORA_MISO,
)

radio = None


def report(label):
    print(
        "%-35s STATUS=0x%02X ERRORS=0x%04X"
        % (
            label,
            raw.get_status(),
            raw.get_device_errors(),
        )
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

    report("Initial configuration")

    print()
    print("===== TEST A: WARM SLEEP =====")

    radio.sleep()
    time.sleep(1)
    radio.wakeup()

    report("Immediately after wakeup")

    raw.clear_device_errors()
    report("After clearing errors")

    started = time.monotonic()
    raw.standby(raw.STDBY_XOSC)

    print(
        "XOSC startup: %.3f ms"
        % ((time.monotonic() - started) * 1000)
    )

    report("After XOSC startup")

    raw.standby()
    report("Returned to RC standby")

    radio.listen()
    report("After entering RX")

    time.sleep(1)
    report("After one second in RX")

    radio.idle()

    print()
    print("===== TEST B: REAPPLY TCXO =====")

    radio.sleep()
    time.sleep(1)
    radio.wakeup()

    report("Immediately after wakeup")

    raw.set_tcxo(1.6, delay_ms=10)
    report("After TCXO configuration")

    raw.clear_device_errors()
    report("After clearing errors")

    started = time.monotonic()
    raw.standby(raw.STDBY_XOSC)

    print(
        "XOSC startup: %.3f ms"
        % ((time.monotonic() - started) * 1000)
    )

    report("After XOSC startup")

    raw.standby()
    radio.listen()

    report("After entering RX")

    time.sleep(1)
    report("After one second in RX")

    radio.idle()

    print()
    print("===== TEST C: SLEEP FROM XOSC =====")

    raw.standby(raw.STDBY_XOSC)
    raw.clear_device_errors()

    report("Before sleep")

    # Bypass sleep(), which normally enters RC standby.
    raw.write_command(0x84, b"\x04")

    time.sleep(1)
    radio.wakeup()

    report("Immediately after wakeup")

    raw.clear_device_errors()
    raw.standby(raw.STDBY_XOSC)

    report("After XOSC startup")

    raw.standby()
    radio.listen()

    report("After entering RX")

    print()
    print("OSCILLATOR DIAGNOSTICS COMPLETE")

finally:
    if radio is not None:
        radio.deinit()

    spi.deinit()
