import board
import busio
import microcontroller

print("TX POWER RANGE PROBE")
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


def create_radio(power=0, ramp=200):
    return SX1262(
        spi,
        board.LORA_CS,
        board.LORA_RESET,
        915.0,
        busy=board.LORA_BUSY,
        dio1=board.LORA_DIO1,
        tx_power=power,
        ramp_time_us=ramp,
    )


try:
    radio = create_radio()
    raw = radio.raw_radio

    commands = []
    original = raw.write_command

    def capture(opcode, data=b""):
        if opcode in (0x95, 0x8E):
            commands.append((opcode, bytes(data)))
        return original(opcode, data)

    raw.write_command = capture

    radio.listen()

    print()
    print("===== COMPLETE POWER RANGE =====")

    for power in range(-9, 23):
        radio.tx_power = power

        valid = (
            radio.tx_power == power
            and radio.ramp_time_us == 200
            and commands[-1] ==
                (0x8E, bytes([power & 255, 0x04]))
            and radio.listening
            and ((raw.get_status() >> 4) & 7) == 5
            and raw.read_register(0x08E7)[0] == 0x38
            and raw.get_device_errors() == 0
        )

        check("Power %+3d dBm" % power, valid)

    check(
        "No PA reconfiguration",
        not any(opcode == 0x95 for opcode, data in commands),
    )

    radio.tx_power = 0

    print()
    print("===== INVALID POWER SETTINGS =====")

    invalid = (
        -10,
        23,
        -9.5,
        0.5,
        14.5,
        22.5,
        float("nan"),
        float("inf"),
        -float("inf"),
    )

    for value in invalid:
        before = len(commands)
        rejected = False

        try:
            radio.tx_power = value
        except ValueError:
            rejected = True

        check("Rejected %s" % value, rejected)
        check("No command issued", len(commands) == before)
        check("Power unchanged", radio.tx_power == 0)
        check("Listening preserved", radio.listening)
        check(
            "Hardware RX mode preserved",
            ((raw.get_status() >> 4) & 7) == 5,
        )

    radio.deinit()
    radio = None

    print()
    print("===== CONSTRUCTOR VALIDATION =====")

    for value in invalid:
        rejected = False

        try:
            radio = create_radio(power=value)
        except ValueError:
            rejected = True
        finally:
            if radio is not None:
                radio.deinit()
                radio = None

        check("Constructor rejected %s" % value, rejected)

    print()
    print("===== VALID CONSTRUCTOR EXTREMES =====")

    for power in (-9, 22, 0):
        radio = create_radio(power=power, ramp=3400)

        check(
            "Constructor power %+d dBm" % power,
            radio.tx_power == power,
        )

        check("Constructor ramp", radio.ramp_time_us == 3400)

        check(
            "Device errors",
            radio.raw_radio.get_device_errors() == 0,
        )

        radio.deinit()
        radio = None

    print()
    print("TX POWER RANGE PROBE PASSED")

finally:
    if radio is not None:
        radio.deinit()

    spi.deinit()
