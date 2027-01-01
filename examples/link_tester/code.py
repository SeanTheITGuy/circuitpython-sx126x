"""Standalone SX1262 LoRa link tester for Heltec Wireless Paper."""

import board
import busio
import microcontroller
import displayio
import terminalio
import struct
import time
import digitalio

from sx126x import SX126x


# --------------------------------------------------
# Configuration
# --------------------------------------------------

FREQUENCY = 915
TX_POWER = 0
TCXO_VOLTAGE = 1.8
POWER_LEVELS = (0, 5, 10)

PING_INTERVAL = 3.0
REPLY_TIMEOUT = 2.0
TURNAROUND = 0.1
DISPLAY_INTERVAL = 10.0
LINK_TIMEOUT = 15.0

PING = 0x01
PONG = 0x02

UID = microcontroller.cpu.uid.hex()

ROLES = {
    "ccba97059100": "RESPONDER",
    "64e833679ca4": "RESPONDER",
    "48ca433b8c18": "INITIATOR",
}

ROLE = ROLES[UID]


# --------------------------------------------------
# Statistics
# --------------------------------------------------

class Statistics:
    def __init__(self):
        self.sent = 0
        self.received = 0
        self.lost = 0
        self.errors = 0

        self.rssi = None
        self.snr = None

        self.remote_rssi = None
        self.remote_snr = None

        self.rtt = None
        self.rtt_avg = None

        self.last_rx = None
        self.last_seq = None

        self.started = time.monotonic()

    @property
    def loss(self):
        total = self.received + self.lost
        return 100 * self.lost / total if total else 0

    @property
    def link(self):
        if self.last_rx is None:
            return "SEARCHING"

        age = time.monotonic() - self.last_rx

        if age > LINK_TIMEOUT:
            return "LINK LOST"

        if age > PING_INTERVAL * 2:
            return "DEGRADED"

        return "CONNECTED"

    def record_rx(self, rssi, snr):
        self.received += 1
        self.rssi = rssi
        self.snr = snr
        self.last_rx = time.monotonic()

    def record_rtt(self, rtt):
        self.rtt = rtt

        if self.rtt_avg is None:
            self.rtt_avg = rtt
        else:
            self.rtt_avg = (
                self.rtt_avg * 0.8 + rtt * 0.2
            )


# --------------------------------------------------
# Display
# --------------------------------------------------

class Dashboard:
    def __init__(self, stats):
        self.stats = stats
        self.display = board.DISPLAY
        self.last_refresh = -DISPLAY_INTERVAL
        self.last_link = None
        self.last_power = None

        self.root = displayio.Group()

        background = displayio.Bitmap(
            self.display.width,
            self.display.height,
            1,
        )

        palette = displayio.Palette(1)
        palette[0] = 0xFFFFFF

        self.root.append(
            displayio.TileGrid(
                background,
                pixel_shader=palette,
            )
        )

        self.font = terminalio.FONT
        self.gw, self.gh = self.font.get_bounding_box()

        self.palette = displayio.Palette(2)
        self.palette[0] = 0xFFFFFF
        self.palette[1] = 0x000000

        self.content = displayio.Group()
        self.root.append(self.content)

        self.display.root_group = self.root

    def text(self, text, x, y, scale=1):
        group = displayio.Group(
            x=x, y=y, scale=scale
        )

        max_chars = (
            (self.display.width - x)
            // (self.gw * scale)
        )

        text = text[:max_chars]

        if not text:
            return

        tiles = displayio.TileGrid(
            self.font.bitmap,
            pixel_shader=self.palette,
            width=len(text),
            height=1,
            tile_width=self.gw,
            tile_height=self.gh,
        )

        for i, char in enumerate(text):
            glyph = self.font.get_glyph(ord(char))

            if glyph is None:
                glyph = self.font.get_glyph(ord("?"))

            tiles[i] = glyph.tile_index

        group.append(tiles)
        self.content.append(group)

    def line(self, y):
        bitmap = displayio.Bitmap(234, 1, 1)

        palette = displayio.Palette(1)
        palette[0] = 0x000000

        self.content.append(
            displayio.TileGrid(
                bitmap,
                pixel_shader=palette,
                x=8,
                y=y,
            )
        )

    def format_value(self, value, fmt):
        return "--" if value is None else fmt % value

    def render(self):
        while len(self.content):
            self.content.pop()

        s = self.stats

        self.text("LoRa LINK TEST", 8, 2, 2)

        self.text(
            "%s | %d MHz | %d dBm" %
            (ROLE, FREQUENCY, TX_POWER),
            8, 27,
        )

        self.line(41)

        self.text(
            "TX:%d RX:%d" % (s.sent, s.received),
            8, 44,
        )

        self.text(
            "Loss: %.1f%%" % s.loss
            if ROLE == "INITIATOR"
            else "Err: %d" % s.errors,
            148, 44,
        )

        self.text(
            "RSSI: " +
            self.format_value(s.rssi, "%.1f dBm"),
            8, 58,
        )

        self.text(
            "SNR: " +
            self.format_value(s.snr, "%.1f"),
            148, 58,
        )

        if ROLE == "INITIATOR":
            self.text(
                "Peer: " +
                self.format_value(
                    s.remote_rssi, "%.1f dBm"
                ),
                8, 72,
            )

            self.text(
                "SNR: " +
                self.format_value(
                    s.remote_snr, "%.1f"
                ),
                148, 72,
            )

            self.text(
                "RTT: " +
                self.format_value(s.rtt, "%.0f ms"),
                8, 86,
            )

            self.text(
                "Avg: " +
                self.format_value(s.rtt_avg, "%.0f"),
                148, 86,
            )

        else:
            self.text(
                "Last sequence: %s" %
                str(s.last_seq),
                8, 72,
            )

            self.text(
                "Uptime: %d sec" %
                (time.monotonic() - s.started),
                8, 86,
            )

        self.line(100)

        self.text(s.link, 8, 104)
        self.text("SF7 BW125", 182, 104)

    def update(self, force=False):
        now = time.monotonic()

        if not force:
            if (now - self.last_refresh < DISPLAY_INTERVAL
                    and self.last_link == self.stats.link
                    and self.last_power == TX_POWER):
                return False

        if self.display.busy:
            return False

        if self.display.time_to_refresh > 0:
            return False

        self.render()
        self.display.refresh()

        self.last_refresh = time.monotonic()
        self.last_link = self.stats.link
        self.last_power = TX_POWER
        return True


# --------------------------------------------------
# Radio initialization
# --------------------------------------------------

print("LoRa LINK TEST")
print("UID:", UID)
print("ROLE:", ROLE)

spi = busio.SPI(
    board.LORA_SCK,
    MOSI=board.LORA_MOSI,
    MISO=board.LORA_MISO,
)

radio = SX126x(
    spi=spi,
    cs=board.LORA_CS,
    reset=board.LORA_RESET,
    busy=board.LORA_BUSY,
    dio1=board.LORA_DIO1,
)

radio.configure_lora(
    frequency=FREQUENCY,
    power=TX_POWER,
    tcxo_voltage=TCXO_VOLTAGE,
)

stats = Statistics()
dashboard = Dashboard(stats)
button = digitalio.DigitalInOut(board.BUTTON0)
button.switch_to_input(pull=digitalio.Pull.UP)
pressed_at = None
last_button = True
changed_at = time.monotonic()
stable_button = True


def service_button():
    global pressed_at, last_button, changed_at, stable_button, TX_POWER
    now = time.monotonic()
    value = button.value
    if value != last_button:
        last_button = value
        changed_at = now
    if value == stable_button or now - changed_at < 0.04:
        return
    stable_button = value
    if not value:
        pressed_at = now
        return
    if pressed_at is None:
        return
    duration = now - pressed_at
    pressed_at = None
    if duration >= 1.0:
        stats.__init__()
        dashboard.last_refresh = -DISPLAY_INTERVAL
        print("Session statistics reset")
    else:
        power = POWER_LEVELS[(POWER_LEVELS.index(TX_POWER) + 1) % len(POWER_LEVELS)]
        radio.idle()
        radio.set_tx_params(power, 200)
        TX_POWER = power
        radio.listen()
        print("TX power:", TX_POWER, "dBm")



# --------------------------------------------------
# Initiator
# --------------------------------------------------

def initiator():
    seq = 0
    next_ping = time.monotonic()
    while True:
        service_button()
        now = time.monotonic()
        if now < next_ping:
            dashboard.update()
            time.sleep(0.02)
            continue
        seq = (seq + 1) & 0xFFFF
        next_ping = now + PING_INTERVAL
        stats.sent += 1
        valid = False
        try:
            started = time.monotonic()
            radio.send(struct.pack(">BH", PING, seq), keep_listening=True)
            deadline = time.monotonic() + REPLY_TIMEOUT
            while time.monotonic() < deadline:
                packet = radio.poll_receive()
                if packet is not None:
                    data, rssi, snr = packet
                    if len(data) == 7:
                        kind, reply_seq, rr, rs = struct.unpack(">BHhh", data)
                        if kind == PONG and reply_seq == seq:
                            stats.record_rx(rssi, snr)
                            stats.remote_rssi = rr / 2
                            stats.remote_snr = rs / 4
                            stats.record_rtt((time.monotonic() - started) * 1000)
                            stats.last_seq = seq
                            valid = True
                            print("SEQ %05d RTT %.1f ms RSSI %.1f SNR %.2f PEER %.1f LOSS %.1f%%" % (seq, stats.rtt, rssi, snr, stats.remote_rssi, stats.loss))
                            break
                time.sleep(0.005)
        except (RuntimeError, TimeoutError) as exc:
            stats.errors += 1
            print("Radio error:", exc)
        if not valid:
            stats.lost += 1
            print("SEQ %05d NO REPLY" % seq)
        dashboard.update()


# --------------------------------------------------
# Responder
# --------------------------------------------------

def responder():
    radio.listen()
    while True:
        service_button()
        try:
            radio.listen()
            packet = radio.poll_receive()

            if packet is not None:
                data, rssi, snr = packet

                if len(data) == 3:
                    kind, seq = struct.unpack(
                        ">BH", data
                    )

                    if kind == PING:
                        stats.record_rx(rssi, snr)
                        stats.last_seq = seq

                        reply = struct.pack(
                            ">BHhh",
                            PONG,
                            seq,
                            int(round(rssi * 2)),
                            int(round(snr * 4)),
                        )

                        time.sleep(TURNAROUND)

                        radio.send(reply, keep_listening=True)
                        stats.sent += 1

                        print(
                            "SEQ %05d PONG "
                            "RSSI %.1f SNR %.2f"
                            % (seq, rssi, snr)
                        )

        except (RuntimeError, TimeoutError) as exc:
            stats.errors += 1
            print("Radio error:", exc)

        dashboard.update()
        time.sleep(0.005)


# --------------------------------------------------
# Main
# --------------------------------------------------

try:
    dashboard.update(force=True)

    if ROLE == "INITIATOR":
        initiator()
    else:
        responder()

finally:
    try:
        radio.standby()
    finally:
        button.deinit()
        radio.deinit()
        spi.deinit()
