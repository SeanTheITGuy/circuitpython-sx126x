import board
import busio
import microcontroller
import time

print("TCXO CONFIGURATION PROBE")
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


class TestRadio(SX126x):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.tcxo_commands = []

    def write_command(self, opcode, data=b""):
        if opcode == 0x97:
            self.tcxo_commands.append(bytes(data))

        return super().write_command(opcode, data)


try:
    radio = TestRadio(
        spi=spi,
        cs=board.LORA_CS,
        reset=board.LORA_RESET,
        busy=board.LORA_BUSY,
        dio1=board.LORA_DIO1,
    )

    print()
    print("===== DEFAULT CONFIGURATION =====")

    radio.configure_lora()

    check(
        "Default TCXO command",
        radio.tcxo_commands == [b"\x02\x00\x01\x40"],
    )

    check("TCXO enabled", radio._tcxo_enabled)
    check("Device errors", radio.get_device_errors() == 0)

    print()
    print("===== EXPLICIT CONFIGURATION =====")

    profiles = (
        (1.6, 10, b"\x00\x00\x02\x80"),
        (1.8, 10, b"\x02\x00\x02\x80"),
        (1.8, 5, b"\x02\x00\x01\x40"),
    )

    for voltage, delay, expected in profiles:
        radio.tcxo_commands.clear()

        radio.configure_lora(
            tcxo_voltage=voltage,
            tcxo_delay_ms=delay,
        )

        print("Voltage %.1f V | Delay %d ms" % (
            voltage, delay,
        ))

        check(
            "Correct TCXO command",
            radio.tcxo_commands == [expected],
        )

        check(
            "Device errors",
            radio.get_device_errors() == 0,
        )

    print()
    print("===== INVALID CONFIGURATION =====")

    radio.tcxo_commands.clear()
    radio.listen()

    for voltage, delay in (
        (1.5, 5),
        (2.0, 5),
        (1.8, -1),
        (1.8, 300000),
        (1.8, float("nan")),
    ):
        rejected = False

        try:
            radio.configure_lora(
                tcxo_voltage=voltage,
                tcxo_delay_ms=delay,
            )
        except ValueError:
            rejected = True

        check(
            "Invalid settings rejected",
            rejected,
        )

        check(
            "Existing RX state preserved",
            radio.listening,
        )

        check(
            "Hardware RX mode preserved",
            ((radio.get_status() >> 4) & 7) == 5,
        )

    check(
        "No invalid TCXO commands issued",
        len(radio.tcxo_commands) == 0,
    )

    radio.idle()
    radio.deinit()
    radio = None

    print()
    print("===== HIGH-LEVEL CONSTRUCTOR =====")

    radio = SX1262(
        spi,
        board.LORA_CS,
        board.LORA_RESET,
        915.0,
        busy=board.LORA_BUSY,
        dio1=board.LORA_DIO1,
    )

    check(
        "Default voltage",
        radio._tcxo_voltage == 1.8,
    )

    check(
        "Default delay",
        radio._tcxo_delay_ms == 5,
    )

    check(
        "TCXO enabled",
        radio.raw_radio._tcxo_enabled,
    )

    print()
    print("===== WARM SLEEP RECOVERY =====")

    for cycle in range(10):
        radio.sleep()
        time.sleep(0.25)
        radio.listen()

        print("Cycle %02d" % (cycle + 1))

        check("Automatic wakeup", not radio.sleeping)
        check("Listening", radio.listening)

        check(
            "Hardware RX mode",
            ((radio.raw_radio.get_status() >> 4) & 7) == 5,
        )

        check(
            "Device errors",
            radio.raw_radio.get_device_errors() == 0,
        )

        radio.idle()

    print()
    print("TCXO CONFIGURATION PROBE PASSED")

finally:
    if radio is not None:
        radio.deinit()

    spi.deinit()
