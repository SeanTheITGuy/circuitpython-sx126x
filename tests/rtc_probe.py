import board
import busio
import microcontroller
import time

print("RTC TIMEOUT ERRATA PROBE")
print("UID:", microcontroller.cpu.uid.hex())

spi = busio.SPI(
    board.LORA_SCK,
    MOSI=board.LORA_MOSI,
    MISO=board.LORA_MISO,
)

RTC_CTRL = 0x0902
EVT_CLR = 0x0944

radio = None


class TestRadio(SX126x):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.rtc_cleanup_count = 0
        self.last_rtc = None
        self.last_event = None

    def stop_rtc(self):
        super().stop_rtc()

        self.rtc_cleanup_count += 1
        self.last_rtc = self.read_register(RTC_CTRL)[0]
        self.last_event = self.read_register(EVT_CLR)[0]


def check(name, condition):
    print("%s: %s" % (
        name,
        "PASS" if condition else "FAIL",
    ))

    if not condition:
        raise RuntimeError("Test failed: " + name)


try:
    radio = TestRadio(
        spi=spi,
        cs=board.LORA_CS,
        reset=board.LORA_RESET,
        busy=board.LORA_BUSY,
        dio1=board.LORA_DIO1,
    )

    radio.configure_lora(
        frequency=915.0,
        power=0,
    )

    print()
    print("===== INITIAL STATE =====")

    check(
        "No unnecessary RTC cleanup",
        radio.rtc_cleanup_count == 0,
    )

    print()
    print("===== TIMED RX =====")

    for index, timeout in enumerate(
        (0.1, 0.25, 0.5, 1.0, 0.1, 0.25)
    ):
        started = time.monotonic()

        packet = radio.receive(timeout=timeout)

        elapsed = time.monotonic() - started

        print()
        print(
            "Cycle %d | Timeout %.2f s | Elapsed %.3f s"
            % (index + 1, timeout, elapsed)
        )

        check("No packet received", packet is None)

        check(
            "RTC cleanup invoked exactly once",
            radio.rtc_cleanup_count == index + 1,
        )

        print(
            "RTC: 0x%02X | Event: 0x%02X"
            % (radio.last_rtc, radio.last_event)
        )

        check("RTC stopped", radio.last_rtc == 0)

        check(
            "Timeout event clear bit",
            bool(radio.last_event & 0x02),
        )

        check("IRQ cleared", radio.get_irq() == 0)

        check(
            "Standby mode restored",
            ((radio.get_status() >> 4) & 7) == 2,
        )

        check(
            "Device errors",
            radio.get_device_errors() == 0,
        )

    print()
    print("===== CONTINUOUS RX ISOLATION =====")

    previous = radio.rtc_cleanup_count

    radio.listen()

    for index in range(20):
        radio.poll_receive()
        time.sleep(0.05)

    check(
        "Continuous RX still active",
        radio.listening,
    )

    check(
        "Hardware RX mode",
        ((radio.get_status() >> 4) & 7) == 5,
    )

    check(
        "No RTC cleanup during continuous RX",
        radio.rtc_cleanup_count == previous,
    )

    radio.idle()

    check(
        "No RTC cleanup on continuous RX exit",
        radio.rtc_cleanup_count == previous,
    )

    print()
    print("===== TIMED RX AFTER WARM SLEEP =====")

    radio.sleep()
    time.sleep(0.25)

    check("Radio sleeping", radio.sleeping)

    packet = radio.receive(timeout=0.25)

    check("Automatic wakeup", not radio.sleeping)

    check("No packet received", packet is None)

    check(
        "RTC cleanup after wakeup",
        radio.rtc_cleanup_count == previous + 1,
    )

    check("RTC stopped", radio.last_rtc == 0)
    check("IRQ cleared", radio.get_irq() == 0)

    check(
        "Final device errors",
        radio.get_device_errors() == 0,
    )

    print()
    print("Total RTC cleanups:", radio.rtc_cleanup_count)
    print("RTC TIMEOUT ERRATA PROBE PASSED")

finally:
    if radio is not None:
        radio.deinit()

    spi.deinit()
