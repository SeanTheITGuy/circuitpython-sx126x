
import board
import busio
import microcontroller

print("RADIO PROBE")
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

    print("BUSY before reset:", radio.busy.value)

    radio.reset()

    print("BUSY after reset:", radio.busy.value)

    radio.standby()

    status = radio.get_status()

    print("Status: 0x%02X" % status)
    print("Chip mode:", (status >> 4) & 0x07)
    print("Command status:", (status >> 1) & 0x07)

    print(
        "Device errors: 0x%04X"
        % radio.get_device_errors()
    )

    print("Initial packet type:", radio.get_packet_type())

    radio.set_packet_type(SX126x.PACKET_TYPE_LORA)

    packet_type = radio.get_packet_type()

    print("Configured packet type:", packet_type)

    sync_word = radio.read_register(0x0740, 2)

    print("LoRa sync word:", sync_word.hex())

    if packet_type != SX126x.PACKET_TYPE_LORA:
        raise RuntimeError("Packet type verification failed")

    if status in (0x00, 0xFF):
        raise RuntimeError("Invalid radio status")

    print("RADIO PROBE PASSED")

finally:
    if radio is not None:
        radio.deinit()

    spi.deinit()

