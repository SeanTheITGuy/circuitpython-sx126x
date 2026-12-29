
class RTCTestRadio(SX126x):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.rtc_cleanup_count = 0
        self.successful_rx_count = 0

    def stop_rtc(self):
        super().stop_rtc()

        self.rtc_cleanup_count += 1

        assert self.read_register(0x0902)[0] == 0
        assert self.read_register(0x0944)[0] & 0x02

    def receive(self, *args, **kwargs):
        before = self.rtc_cleanup_count

        packet = super().receive(*args, **kwargs)

        assert self.rtc_cleanup_count == before + 1
        assert self.get_irq() == 0

        if packet is not None:
            self.successful_rx_count += 1

            print(
                "RTC cleanup after successful RX: PASS (%d)"
                % self.successful_rx_count
            )

        return packet


import board
import busio
import microcontroller
import time
import struct

PING = 0x01
PONG = 0x02

# Defaults, optionally overridden by the host test runner.
COUNT = globals().get("TEST_COUNT", 20)
INTERVAL = globals().get("TEST_INTERVAL", 0.5)
REPLY_TIMEOUT = globals().get("TEST_REPLY_TIMEOUT", 2.0)
TURNAROUND = 0.1

SF = globals().get("TEST_SF", 7)
BW = globals().get("TEST_BW", 125)
CR = globals().get("TEST_CR", 5)
PREAMBLE = globals().get("TEST_PREAMBLE", 8)
CRC = globals().get("TEST_CRC", True)
SYNC_WORD = globals().get("TEST_SYNC_WORD", 0x1424)

TX_TIMEOUT = globals().get("TEST_TX_TIMEOUT", 3.0)
RX_TIMEOUT = globals().get("TEST_RX_TIMEOUT", 3.0)

uid = microcontroller.cpu.uid.hex()

roles = {
    "64e833679ca4": "RESPONDER",
    "48ca433b8c18": "INITIATOR",
}

role = roles[uid]

print("PING/PONG PROBE")
print("UID:", uid)
print("ROLE:", role)

spi = busio.SPI(
    board.LORA_SCK,
    MOSI=board.LORA_MOSI,
    MISO=board.LORA_MISO,
)

radio = None


def average(values):
    return sum(values) / len(values) if values else 0


def initiator():
    sent = 0
    received = 0
    latencies = []
    local_rssis = []
    local_snrs = []
    remote_rssis = []
    remote_snrs = []

    time.sleep(globals().get("TEST_START_DELAY", 3.0))

    for seq in range(1, COUNT + 1):
        payload = struct.pack(">BH", PING, seq)

        started = time.monotonic()

        radio.send(payload, timeout=TX_TIMEOUT)
        sent += 1

        packet = radio.receive(timeout=REPLY_TIMEOUT)

        elapsed = (time.monotonic() - started) * 1000

        if packet is None:
            print("SEQ %03d TIMEOUT" % seq)
            time.sleep(INTERVAL)
            continue

        data, rssi, snr = packet

        if len(data) != 7:
            print("SEQ %03d INVALID LENGTH" % seq)
            time.sleep(INTERVAL)
            continue

        kind, reply_seq, remote_rssi, remote_snr = (
            struct.unpack(">BHhh", data)
        )

        if kind != PONG or reply_seq != seq:
            print("SEQ %03d INVALID REPLY" % seq)
            time.sleep(INTERVAL)
            continue

        remote_rssi /= 2
        remote_snr /= 4

        received += 1

        latencies.append(elapsed)
        local_rssis.append(rssi)
        local_snrs.append(snr)
        remote_rssis.append(remote_rssi)
        remote_snrs.append(remote_snr)

        print(
            "SEQ %03d RTT %6.1f ms | "
            "LOCAL RSSI %6.1f SNR %5.2f | "
            "REMOTE RSSI %6.1f SNR %5.2f"
            % (
                seq, elapsed,
                rssi, snr,
                remote_rssi, remote_snr,
            )
        )

        time.sleep(INTERVAL)

    print()
    print("===== SUMMARY =====")
    print("Sent:", sent)
    print("Received:", received)
    print("Lost:", sent - received)
    print("Loss: %.1f%%" % (
        100 * (sent - received) / sent
    ))

    if latencies:
        print("RTT min: %.1f ms" % min(latencies))
        print("RTT avg: %.1f ms" % average(latencies))
        print("RTT max: %.1f ms" % max(latencies))

        print("Local RSSI avg: %.2f dBm" %
              average(local_rssis))
        print("Local SNR avg: %.2f dB" %
              average(local_snrs))

        print("Remote RSSI avg: %.2f dBm" %
              average(remote_rssis))
        print("Remote SNR avg: %.2f dB" %
              average(remote_snrs))

    if received == COUNT:
        print("PING/PONG PROBE PASSED")
    else:
        print("PING/PONG PROBE INCOMPLETE")


def responder():
    received = 0
    replied = 0
    seen = set()

    deadline = time.monotonic() + 120

    print("Waiting for PING packets...")

    while time.monotonic() < deadline:
        packet = radio.receive(timeout=RX_TIMEOUT)

        if packet is None:
            continue

        data, rssi, snr = packet

        if len(data) != 3:
            continue

        kind, seq = struct.unpack(">BH", data)

        if kind != PING:
            continue

        received += 1
        seen.add(seq)

        reply = struct.pack(
            ">BHhh",
            PONG,
            seq,
            int(round(rssi * 2)),
            int(round(snr * 4)),
        )

        # Give the initiator time to enter RX mode.
        time.sleep(TURNAROUND)

        radio.send(reply, timeout=TX_TIMEOUT)
        replied += 1

        print(
            "SEQ %03d PONG | RSSI %6.1f SNR %5.2f"
            % (seq, rssi, snr)
        )

        if seq == COUNT:
            break

    print()
    print("===== SUMMARY =====")
    print("Received:", received)
    print("Replied:", replied)
    print("Unique sequences:", len(seen))
    print("Duplicates:", received - len(seen))

    if len(seen) == COUNT:
        print("RESPONDER PROBE PASSED")
    else:
        print("RESPONDER PROBE INCOMPLETE")


try:
    radio = RTCTestRadio(
        spi=spi,
        cs=board.LORA_CS,
        reset=board.LORA_RESET,
        busy=board.LORA_BUSY,
        dio1=board.LORA_DIO1,
    )

    radio.configure_lora(
        frequency=915,
        power=0,
        spreading_factor=SF,
        bandwidth=BW,
        coding_rate=CR,
        preamble_length=PREAMBLE,
        crc=CRC,
        sync_word=SYNC_WORD,
    )

    print("Radio configured")
    print("SF:", radio.spreading_factor)
    print("BW: %g kHz" % radio.bandwidth)
    print("CR: 4/%d" % radio.coding_rate)
    print("LDRO:", radio.ldro)
    print("Preamble:", radio.preamble_length)
    print("CRC:", radio.crc)
    print("Sync word: 0x%04X" % SYNC_WORD)
    print("Symbol duration: %.3f ms" %
          radio.symbol_duration_ms)
    print("Errors: 0x%04X" % radio.get_device_errors())

    if role == "INITIATOR":
        initiator()
    else:
        responder()

    print("Final errors: 0x%04X" %
          radio.get_device_errors())

finally:
    if radio is not None:
        try:
            radio.standby()
        finally:
            radio.deinit()

    spi.deinit()
