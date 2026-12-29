import board
import busio
import microcontroller
import time

print("OCP CONFIGURATION AUDIT")
print("UID:", microcontroller.cpu.uid.hex())

spi = busio.SPI(
    board.LORA_SCK,
    MOSI=board.LORA_MOSI,
    MISO=board.LORA_MISO,
)

radio = None

try:
    radio = SX126x(
        spi=spi,
        cs=board.LORA_CS,
        reset=board.LORA_RESET,
        busy=board.LORA_BUSY,
        dio1=board.LORA_DIO1,
    )

    def report(label):
        value = radio.read_register(0x08E7)[0]

        print(
            "%s: 0x%02X (%.1f mA)"
            % (label, value, (value & 0x3F) * 2.5)
        )

        return value

    radio.reset()
    radio.standby()

    report("After reset")

    radio.write_command(
        0x95, b"\x02\x02\x00\x01"
    )

    value = report("After SetPaConfig")

    assert value == 0x38

    radio.configure_lora(
        frequency=915,
        power=0,
        tcxo_voltage=1.8,
    )

    value = report("After configure_lora")

    assert value == 0x38

    for cycle in range(5):
        radio.sleep()
        time.sleep(0.25)
        radio.wakeup()

        value = report(
            "After warm sleep %d" % (cycle + 1)
        )

        assert value == 0x38
        assert radio.get_device_errors() == 0

    print("OCP CONFIGURATION AUDIT PASSED")

finally:
    if radio is not None:
        radio.deinit()

    spi.deinit()
