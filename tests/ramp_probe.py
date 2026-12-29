import board
import busio
import microcontroller

print("PA RAMP CONFIGURATION PROBE")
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
    commands = []
    original = raw.write_command

    def capture(opcode, data=b""):
        if opcode == 0x8E:
            commands.append(bytes(data))
        return original(opcode, data)

    raw.write_command = capture

    check("Default ramp", radio.ramp_time_us == 200)
    check("Default power", radio.tx_power == 0)

    radio.listen()

    print()
    print("===== ALL RAMP SETTINGS =====")

    for code, ramp in enumerate((
        10, 20, 40, 80, 200, 800, 1700, 3400
    )):
        radio.ramp_time_us = ramp

        print("Ramp: %d us" % ramp)

        check("Command encoding",
              commands[-1] == bytes([0, code]))

        check("Ramp property",
              radio.ramp_time_us == ramp)

        check("Power preserved",
              radio.tx_power == 0)

        check("Listening preserved",
              radio.listening)

        check("Hardware RX mode",
              ((raw.get_status() >> 4) & 7) == 5)

        check("Device errors",
              raw.get_device_errors() == 0)

    print()
    print("===== POWER CHANGES =====")

    # Configuration only; no RF transmission.
    for power in (-9, -3, 0, 5, 10, 14, 0):
        radio.tx_power = power

        print("Power setting:", power)

        check("Command encoding",
              commands[-1] == bytes([power & 255, 7]))

        check("Ramp preserved",
              radio.ramp_time_us == 3400)

        check("Power property",
              radio.tx_power == power)

        check("Hardware RX mode",
              ((raw.get_status() >> 4) & 7) == 5)

    print()
    print("===== INVALID RAMP SETTINGS =====")

    for value in (0, -1, 100, 400, 3401):
        before = len(commands)
        rejected = False

        try:
            radio.ramp_time_us = value
        except ValueError:
            rejected = True

        check("Invalid ramp rejected", rejected)
        check("No command issued", len(commands) == before)
        check("Listening preserved", radio.listening)
        check("Ramp unchanged", radio.ramp_time_us == 3400)

    radio.idle()

    check("Final device errors",
          raw.get_device_errors() == 0)

    print()
    print("PA RAMP CONFIGURATION PROBE PASSED")

finally:
    if radio is not None:
        radio.deinit()

    spi.deinit()
