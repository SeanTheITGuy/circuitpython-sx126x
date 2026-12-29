"""Native CircuitPython SX126x radio driver."""

import time
import digitalio


class SX126x:
    GET_STATUS = 0xC0
    SET_STANDBY = 0x80
    GET_DEVICE_ERRORS = 0x17
    CLEAR_DEVICE_ERRORS = 0x07
    GET_PACKET_TYPE = 0x11
    SET_PACKET_TYPE = 0x8A
    READ_REGISTER = 0x1D
    WRITE_REGISTER = 0x0D

    STDBY_RC = 0x00
    STDBY_XOSC = 0x01

    PACKET_TYPE_GFSK = 0x00
    PACKET_TYPE_LORA = 0x01

    def __init__(
        self,
        spi,
        cs,
        reset,
        busy,
        dio1,
        baudrate=2_000_000,
        timeout=1.0,
    ):
        self.spi = spi
        self.baudrate = baudrate
        self.timeout = timeout

        self.cs = digitalio.DigitalInOut(cs)
        self.cs.switch_to_output(value=True)

        self.reset_pin = digitalio.DigitalInOut(reset)
        self.reset_pin.switch_to_output(value=True)

        self.busy = digitalio.DigitalInOut(busy)
        self.busy.switch_to_input()

        self.dio1 = digitalio.DigitalInOut(dio1)
        self.dio1.switch_to_input()

    def wait_busy(self):
        deadline = time.monotonic() + self.timeout

        while self.busy.value:
            if time.monotonic() >= deadline:
                raise TimeoutError("SX126x BUSY timeout")
            time.sleep(0.001)

    def reset(self):
        self.cs.value = True
        self.reset_pin.value = False
        time.sleep(0.010)
        self.reset_pin.value = True
        time.sleep(0.020)
        self.wait_busy()

    def transfer(self, data):
        self.wait_busy()

        deadline = time.monotonic() + self.timeout

        while not self.spi.try_lock():
            if time.monotonic() >= deadline:
                raise TimeoutError("SPI lock timeout")
            time.sleep(0.001)

        response = bytearray(len(data))

        try:
            self.spi.configure(
                baudrate=self.baudrate,
                polarity=0,
                phase=0,
            )

            self.cs.value = False

            try:
                self.spi.write_readinto(data, response)
            finally:
                self.cs.value = True

        finally:
            self.spi.unlock()

        self.wait_busy()
        return response

    def write_command(self, opcode, data=b""):
        return self.transfer(bytes([opcode]) + bytes(data))

    def read_command(self, opcode, length):
        response = self.transfer(
            bytes([opcode, 0x00]) + bytes(length)
        )
        return bytes(response[2:])

    def get_status(self):
        return self.transfer(b"\xC0\x00")[1]

    def standby(self, mode=STDBY_RC):
        self.write_command(self.SET_STANDBY, bytes([mode]))

    def get_device_errors(self):
        data = self.read_command(self.GET_DEVICE_ERRORS, 2)
        return (data[0] << 8) | data[1]

    def clear_device_errors(self):
        self.write_command(
            self.CLEAR_DEVICE_ERRORS,
            b"\x00\x00",
        )

    def get_packet_type(self):
        return self.read_command(self.GET_PACKET_TYPE, 1)[0]

    def set_packet_type(self, packet_type):
        self.write_command(
            self.SET_PACKET_TYPE,
            bytes([packet_type]),
        )

    def read_register(self, address, length=1):
        header = bytes([
            self.READ_REGISTER,
            (address >> 8) & 0xFF,
            address & 0xFF,
            0x00,
        ])

        response = self.transfer(header + bytes(length))
        return bytes(response[4:])

    def write_register(self, address, data):
        header = bytes([
            self.WRITE_REGISTER,
            (address >> 8) & 0xFF,
            address & 0xFF,
        ])

        self.transfer(header + bytes(data))

    def deinit(self):
        self.cs.deinit()
        self.reset_pin.deinit()
        self.busy.deinit()
        self.dio1.deinit()

    def set_tcxo(self, voltage, delay_ms=5):
        """Configure DIO3-controlled TCXO supply."""
        voltages = {
            1.6: 0x00,
            1.7: 0x01,
            1.8: 0x02,
            2.2: 0x03,
            2.4: 0x04,
            2.7: 0x05,
            3.0: 0x06,
            3.3: 0x07,
        }

        ticks = int(delay_ms * 64)

        self.write_command(0x97, bytes([
            voltages[voltage],
            (ticks >> 16) & 0xFF,
            (ticks >> 8) & 0xFF,
            ticks & 0xFF,
        ]))

    def set_rf_switch(self, enabled=True):
        """Enable DIO2 automatic RF switch control."""
        self.write_command(0x9D, bytes([int(enabled)]))

    def calibrate(self, mask=0x7F):
        self.write_command(0x89, bytes([mask]))

    def calibrate_image(self, frequency_mhz):
        if 902 <= frequency_mhz <= 928:
            data = b"\xE1\xE9"
        elif 863 <= frequency_mhz <= 870:
            data = b"\xD7\xDB"
        elif 779 <= frequency_mhz <= 787:
            data = b"\xC1\xC5"
        elif 470 <= frequency_mhz <= 510:
            data = b"\x75\x81"
        elif 430 <= frequency_mhz <= 440:
            data = b"\x6B\x6F"
        else:
            raise ValueError("Unsupported calibration band")

        self.write_command(0x98, data)

    def set_frequency(self, frequency_mhz):
        frequency_hz = int(frequency_mhz * 1_000_000)
        word = (frequency_hz << 25) // 32_000_000

        self.write_command(
            0x86, word.to_bytes(4, "big")
        )
