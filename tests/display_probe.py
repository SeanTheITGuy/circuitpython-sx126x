import board
import busio
import microcontroller
import displayio
import terminalio
import time

print("DISPLAY PROBE")
print("UID:", microcontroller.cpu.uid.hex())

display = board.DISPLAY

print("Display:", display)
print("Display API:", dir(display))
print("Width:", display.width)
print("Height:", display.height)
print("Rotation:", display.rotation)
print("Busy:", display.busy)
print("Time to refresh:", display.time_to_refresh)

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

    radio.configure_lora(
        frequency=915,
        power=0,
    )

    print("Radio configured")
    print("Radio errors: 0x%04X" %
          radio.get_device_errors())

    root = displayio.Group()

    # White background.
    background = displayio.Bitmap(
        display.width, display.height, 1
    )

    palette = displayio.Palette(1)
    palette[0] = 0xFFFFFF

    root.append(
        displayio.TileGrid(
            background,
            pixel_shader=palette,
        )
    )

    # Built-in bitmap font.
    font = terminalio.FONT
    glyph_width, glyph_height = font.get_bounding_box()

    print("Font size:", glyph_width, glyph_height)

    text_palette = displayio.Palette(2)
    text_palette[0] = 0xFFFFFF
    text_palette[1] = 0x000000

    def add_text(text, x, y, scale=1):
        group = displayio.Group(
            x=x, y=y, scale=scale
        )

        tiles = displayio.TileGrid(
            font.bitmap,
            pixel_shader=text_palette,
            width=len(text),
            height=1,
            tile_width=glyph_width,
            tile_height=glyph_height,
        )

        for i, char in enumerate(text):
            glyph = font.get_glyph(ord(char))
            tiles[i] = glyph.tile_index

        group.append(tiles)
        root.append(group)

    add_text("LoRa LINK TEST", 8, 8, 2)
    add_text("CircuitPython SX1262", 8, 38)
    add_text("Radio: ONLINE", 8, 56)
    add_text("Frequency: 915 MHz", 8, 74)
    add_text("Device errors: 0x0000", 8, 92)
    add_text("UID: " + microcontroller.cpu.uid.hex(),
             8, 110)

    display.root_group = root

    print("Waiting for display refresh...")

    deadline = time.monotonic() + 90

    while display.busy or display.time_to_refresh > 0:
        if time.monotonic() >= deadline:
            raise RuntimeError("Display refresh timeout")

        time.sleep(0.1)

    started = time.monotonic()
    display.refresh()

    print("Display refresh initiated")

    checks = 0

    # Verify radio SPI access while the display refreshes.
    while display.busy:
        status = radio.get_status()

        if ((status >> 4) & 7) != 2:
            raise RuntimeError("Unexpected radio status")

        checks += 1
        time.sleep(0.1)

        if time.monotonic() - started > 30:
            raise RuntimeError("Display busy timeout")

    print("Refresh duration: %.2f seconds" %
          (time.monotonic() - started))

    print("Concurrent radio checks:", checks)
    print("Final radio status: 0x%02X" %
          radio.get_status())
    print("Final radio errors: 0x%04X" %
          radio.get_device_errors())

    print("DISPLAY PROBE PASSED")

finally:
    if radio is not None:
        try:
            radio.standby()
        finally:
            radio.deinit()

    spi.deinit()
