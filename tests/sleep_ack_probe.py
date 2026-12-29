import board
import busio
import microcontroller
import time

uid = microcontroller.cpu.uid.hex()

roles = {
    "64e833679ca4": "RECEIVER",
    "48ca433b8c18": "TRANSMITTER",
}

role = roles[uid]

print("RELIABLE DATAGRAM PROBE")
print("UID:", uid)
print("ROLE:", role)

spi = busio.SPI(
    board.LORA_SCK,
    MOSI=board.LORA_MOSI,
    MISO=board.LORA_MISO,
)


class TestRadio(SX1262):
    """Test-only radio capable of suppressing one ACK."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.drop_next_ack = False
        self.dropped_acks = 0
        self.sent_acks = 0

    def send(self, data, **kwargs):
        flags = kwargs.get("flags")

        if flags is not None and flags & self.FLAGS_ACK:
            if self.drop_next_ack:
                self.drop_next_ack = False
                self.dropped_acks += 1

                print("TEST: deliberately dropping ACK")
                return True

            self.sent_acks += 1
            print("ACK sent")

        return super().send(data, **kwargs)


radio = None


def check(name, actual, expected):
    print("%s: %s" % (
        name,
        "PASS" if actual == expected else "FAIL",
    ))

    if actual != expected:
        print("Actual:", actual)
        print("Expected:", expected)
        raise RuntimeError("Test failed: " + name)


def transmitter():
    radio.node = 1
    radio.destination = 2
    radio.ack_wait = 0.5
    radio.ack_retries = 3
    radio.flags = 0x03

    time.sleep(2)

    for seq in range(1, 6):
        started = time.monotonic()

        result = radio.send_with_ack(
            ("Message %d" % seq).encode()
        )

        elapsed = time.monotonic() - started

        check("Reliable message %d" % seq, result, True)
        print("Elapsed: %.3f seconds" % elapsed)

        check("Application flags preserved", radio.flags, 3)

        time.sleep(0.5)

    # Receiver deliberately suppresses the first ACK
    # for this packet.
    started = time.monotonic()

    check(
        "Recovery from lost ACK",
        radio.send_with_ack(b"Retry test"),
        True,
    )

    print(
        "Retry elapsed: %.3f seconds"
        % (time.monotonic() - started)
    )

    time.sleep(0.5)

    # No node exists at this address.
    radio.destination = 99
    radio.ack_retries = 2

    check(
        "Unreachable destination",
        radio.send_with_ack(b"Nobody home"),
        False,
    )

    # Broadcasts should succeed without an ACK.
    radio.destination = 255

    check(
        "Reliable broadcast",
        radio.send_with_ack(b"Broadcast"),
        True,
    )

    print("TRANSMITTER PROBE PASSED")


def receiver():
    radio.node = 2
    radio.destination = 1

    radio.listen()

    for seq in range(1, 6):
        expected = ("Message %d" % seq).encode()

        packet = radio.receive(
            timeout=30,
            with_ack=True,
        )

        check(
            "Reliable message %d" % seq,
            packet,
            bytearray(expected),
        )

    radio.drop_next_ack = True

    check(
        "Retry test delivered",
        radio.receive(timeout=10, with_ack=True),
        bytearray(b"Retry test"),
    )

    # The next receive call must process and acknowledge
    # the retry without delivering it a second time.
    # It must also ignore packets addressed to node 99.
    check(
        "Duplicate suppression and broadcast",
        radio.receive(timeout=15, with_ack=True),
        bytearray(b"Broadcast"),
    )

    check("Deliberately dropped ACKs", radio.dropped_acks, 1)
    check("Successful ACK transmissions", radio.sent_acks, 6)
    check("CRC errors", radio.crc_error_count, 0)

    print("RECEIVER PROBE PASSED")


try:
    radio = TestRadio(
        spi,
        board.LORA_CS,
        board.LORA_RESET,
        915.0,
        busy=board.LORA_BUSY,
        dio1=board.LORA_DIO1,
    )

    # Allow the sender time to return to RX.
    radio.ack_delay = 0.05

    # Nondefault modem configuration.
    radio.spreading_factor = 9
    radio.signal_bandwidth = 250000
    radio.coding_rate = 6
    radio.preamble_length = 16

    print("Entering warm sleep")

    radio.sleep()
    time.sleep(1)

    assert radio.sleeping
    assert radio.raw_radio.busy.value

    print("Physical sleep confirmed: PASS")
    print("Ready for automatic wakeup")

    # Leave the radio asleep. The existing send/listen
    # operations must wake it automatically.


    if role == "TRANSMITTER":
        transmitter()
    else:
        receiver()

    check(
        "Device errors",
        radio.raw_radio.get_device_errors(),
        0,
    )

finally:
    if radio is not None:
        radio.deinit()

    spi.deinit()
