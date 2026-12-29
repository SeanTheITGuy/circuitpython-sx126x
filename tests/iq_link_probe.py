import board
import busio
import microcontroller
import time

UID = microcontroller.cpu.uid.hex()
INITIATOR = UID == "48ca433b8c18"

PHASES = (
    (False, False),
    (True, True),
    (True, False),
    (False, True),
    (False, False),
)

COUNT = 3

print("IQ POLARITY LINK PROBE")
print("UID:", UID)
print("ROLE:", "INITIATOR" if INITIATOR else "RESPONDER")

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


def receive_expected(expected, timeout):
    deadline = time.monotonic() + timeout

    while time.monotonic() < deadline:
        remaining = deadline - time.monotonic()

        packet = radio.receive(
            timeout=max(0, remaining)
        )

        if packet is not None and bytes(packet) == expected:
            return True

    return False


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

    radio.node = 1 if INITIATOR else 2
    radio.destination = 2 if INITIATOR else 1

    radio.listen()

    if INITIATOR:
        time.sleep(2)

    for index, (tx_iq, rx_iq) in enumerate(PHASES):
        phase = index + 1
        matching = tx_iq == rx_iq

        print()
        print("===== PHASE %d =====" % phase)
        print("Initiator inverted:", tx_iq)
        print("Responder inverted:", rx_iq)
        print("Expected communication:", matching)

        # Synchronize each phase using standard IQ.
        radio.invert_iq = False

        control = bytes([0xA0, phase])
        ready = bytes([0xA1, phase])

        if INITIATOR:
            check(
                "Control transmitted",
                radio.send(control, keep_listening=True),
            )

            check(
                "Responder ready",
                receive_expected(ready, 5),
            )

            radio.invert_iq = tx_iq

            # Allow responder to change polarity.
            time.sleep(0.5)

            received = 0

            for seq in range(COUNT):
                ping = bytes([0xB0, phase, seq])
                pong = bytes([0xB1, phase, seq])

                check(
                    "PING transmitted",
                    radio.send(
                        ping,
                        keep_listening=True,
                    ),
                )

                success = receive_expected(pong, 0.75)

                if success:
                    received += 1

                print(
                    "SEQ %d: %s"
                    % (seq, "PONG" if success else "TIMEOUT")
                )

                time.sleep(0.25)

            expected = COUNT if matching else 0

            check(
                "Expected round trips",
                received == expected,
            )

            radio.invert_iq = False

            # Allow responder to finish its test window.
            time.sleep(4)

        else:
            check(
                "Phase control received",
                receive_expected(control, 30),
            )

            time.sleep(0.1)

            check(
                "Ready transmitted",
                radio.send(ready, keep_listening=True),
            )

            radio.invert_iq = rx_iq

            received = set()
            deadline = time.monotonic() + 4.5

            while time.monotonic() < deadline:
                packet = radio.receive(timeout=0.1)

                if packet is None:
                    continue

                if (
                    len(packet) != 3
                    or packet[0] != 0xB0
                    or packet[1] != phase
                ):
                    continue

                seq = packet[2]
                received.add(seq)

                print("SEQ %d: PING received" % seq)

                time.sleep(0.05)

                radio.send(
                    bytes([0xB1, phase, seq]),
                    keep_listening=True,
                )

            expected = COUNT if matching else 0

            check(
                "Expected unique packets",
                len(received) == expected,
            )

            radio.invert_iq = False

        check(
            "Device errors",
            raw.get_device_errors() == 0,
        )

    print()
    print("IQ POLARITY LINK PROBE PASSED")

finally:
    if radio is not None:
        radio.deinit()

    spi.deinit()
