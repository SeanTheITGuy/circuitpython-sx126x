import board
import busio
import microcontroller
import time

print("STANDARD PA CONFIGURATION PROBE")
print("UID:", microcontroller.cpu.uid.hex())

spi = busio.SPI(
    board.LORA_SCK,
    MOSI=board.LORA_MOSI,
    MISO=board.LORA_MISO,
)

radio = None


def check(name, condition):
    print(name + ": " + ("PASS" if condition else "FAIL"))
    if not condition:
        raise RuntimeError(name)


class TestRadio(SX126x):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.pa_commands = []
        self.tx_commands = []

    def write_command(self, opcode, data=b""):
        if opcode == 0x95:
            self.pa_commands.append(bytes(data))

        if opcode == 0x8E:
            self.tx_commands.append(bytes(data))

        return super().write_command(opcode, data)


try:
    radio = TestRadio(
        spi=spi,
        cs=board.LORA_CS,
        reset=board.LORA_RESET,
        busy=board.LORA_BUSY,
        dio1=board.LORA_DIO1,
    )

    radio.configure_lora(
        frequency=915,
        power=0,
    )

    check(
        "Standard PA configuration",
        radio.pa_commands == [b"\x04\x07\x00\x01"],
    )

    check(
        "Default TX parameters",
        radio.tx_commands == [b"\x00\x04"],
    )

    check(
        "Automatic OCP configuration",
        radio.read_register(0x08E7)[0] == 0x38,
    )

    check(
        "PA clamp workaround",
        radio.read_register(0x08D8)[0] & 0x1E == 0x1E,
    )

    check(
        "Device errors",
        radio.get_device_errors() == 0,
    )

    print()
    print("===== POWER CONFIGURATION =====")

    # Configuration only, no RF transmission.
    for power in (-9, -3, 0, 5, 10, 14, 0):
        radio.set_tx_params(power, 200)

        print("Power setting:", power)

        check(
            "TX parameter encoding",
            radio.tx_commands[-1]
            == bytes([power & 255, 0x04]),
        )

        check(
            "OCP unchanged",
            radio.read_register(0x08E7)[0] == 0x38,
        )

        check(
            "Device errors",
            radio.get_device_errors() == 0,
        )

    check(
        "PA configured only once",
        len(radio.pa_commands) == 1,
    )

    print()
    print("===== WARM SLEEP RECOVERY =====")

    for cycle in range(10):
        radio.sleep()
        time.sleep(0.25)
        radio.listen()

        print("Cycle %02d" % (cycle + 1))

        check(
            "OCP retained",
            radio.read_register(0x08E7)[0] == 0x38,
        )

        check(
            "PA clamp retained",
            radio.read_register(0x08D8)[0] & 0x1E == 0x1E,
        )

        check(
            "Hardware RX mode",
            ((radio.get_status() >> 4) & 7) == 5,
        )

        check(
            "Device errors",
            radio.get_device_errors() == 0,
        )

        radio.idle()

    check(
        "No unnecessary PA reconfiguration",
        len(radio.pa_commands) == 1,
    )

    print()
    print("STANDARD PA CONFIGURATION PROBE PASSED")

finally:
    if radio is not None:
        radio.deinit()

    spi.deinit()
