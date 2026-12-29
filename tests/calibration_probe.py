import board
import busio
import microcontroller
import time

print("CALIBRATION PROBE")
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

    radio.reset()
    radio.standby()

    print("Initial status: 0x%02X" % radio.get_status())
    print("Initial errors: 0x%04X" % radio.get_device_errors())

    print("Configuring TCXO at 1.6V...")
    radio.set_tcxo(1.6, delay_ms=10)
    radio.clear_device_errors()

    print("Entering XOSC standby...")
    radio.standby(SX126x.STDBY_XOSC)
    time.sleep(0.05)

    status = radio.get_status()
    errors = radio.get_device_errors()

    print("XOSC status: 0x%02X" % status)
    print("XOSC mode:", (status >> 4) & 7)
    print("XOSC errors: 0x%04X" % errors)

    if ((status >> 4) & 7) != 3 or errors:
        raise RuntimeError("XOSC startup failed")

    radio.standby()

    print("Running calibration...")
    radio.calibrate(0x7F)

    errors = radio.get_device_errors()
    print("Calibration errors: 0x%04X" % errors)

    if errors:
        raise RuntimeError("Calibration failed")

    radio.set_packet_type(SX126x.PACKET_TYPE_LORA)

    print("Calibrating 915 MHz image...")
    radio.calibrate_image(915)

    print("Setting frequency...")
    radio.set_frequency(915)

    errors = radio.get_device_errors()
    print("Final errors: 0x%04X" % errors)
    print("Final status: 0x%02X" % radio.get_status())

    if errors:
        raise RuntimeError("Radio configuration failed")

    print("CALIBRATION PROBE PASSED")

finally:
    if radio is not None:
        try:
            radio.standby()
        finally:
            radio.deinit()

    spi.deinit()
