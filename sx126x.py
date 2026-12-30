"""Native CircuitPython SX126x radio driver."""

import time
import random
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

        self.preamble_length = 8
        self.crc = True
        self.invert_iq = False
        self.spreading_factor = 7
        self.bandwidth = 125
        self.coding_rate = 5
        self.ldro = False
        self._listening = False
        self._sleeping = False
        self._tcxo_enabled = False
        self.wakeup_xosc_error_count = 0
        self.last_rssi = 0.0
        self.last_snr = 0.0
        self.crc_error_count = 0
        self.header_error_count = 0

        self._owned_pins = []

        self.cs = self._make_pin(cs)
        self.cs.switch_to_output(value=True)

        self.reset_pin = self._make_pin(reset)
        self.reset_pin.switch_to_output(value=True)

        self.busy = self._make_pin(busy)
        self.busy.switch_to_input()

        self.dio1 = self._make_pin(dio1)
        self.dio1.switch_to_input()

    def _make_pin(self, pin):
        """Accept a board pin or an existing DigitalInOut."""
        if isinstance(pin, digitalio.DigitalInOut):
            return pin

        gpio = digitalio.DigitalInOut(pin)
        self._owned_pins.append(gpio)
        return gpio

    def wait_busy(self):
        deadline = time.monotonic() + self.timeout

        while self.busy.value:
            if time.monotonic() >= deadline:
                raise TimeoutError("SX126x BUSY timeout")
            time.sleep(0.001)

    def reset(self):
        self._listening = False
        self._sleeping = False
        self._tcxo_enabled = False
        self.cs.value = True
        self.reset_pin.value = False
        time.sleep(0.010)
        self.reset_pin.value = True
        time.sleep(0.020)
        self.wait_busy()

    def transfer(self, data):
        entering_sleep = data[0] == 0x84

        if self._sleeping:
            self.wakeup()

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

        if entering_sleep:
            self._sleeping = True
            self._listening = False

            # Allow configuration retention and shutdown.
            time.sleep(0.002)
        else:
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
        self._listening = False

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
        for pin in self._owned_pins:
            pin.deinit()

        self._owned_pins.clear()

    @staticmethod
    def _tcxo_parameters(voltage, delay_ms):
        """Validate TCXO settings and encode command parameters."""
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

        if voltage not in voltages:
            raise ValueError("Unsupported TCXO voltage")

        if not 0 <= delay_ms <= 0xFFFFFF / 64:
            raise ValueError("TCXO startup delay out of range")

        ticks = int(delay_ms * 64)

        return bytes([
            voltages[voltage],
            (ticks >> 16) & 0xFF,
            (ticks >> 8) & 0xFF,
            ticks & 0xFF,
        ])

    def set_tcxo(self, voltage, delay_ms=5):
        """Configure DIO3-controlled TCXO supply."""
        params = self._tcxo_parameters(voltage, delay_ms)
        self.write_command(0x97, params)
        self._tcxo_enabled = True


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

    IRQ_TX_DONE = 0x0001
    IRQ_RX_DONE = 0x0002
    IRQ_HEADER_ERROR = 0x0020
    IRQ_CRC_ERROR = 0x0040
    IRQ_TIMEOUT = 0x0200
    IRQ_ALL = 0x03FF

    LORA_BANDWIDTHS = {
        7.8: 0x00,
        10.4: 0x08,
        15.6: 0x01,
        20.8: 0x09,
        31.25: 0x02,
        41.7: 0x0A,
        62.5: 0x03,
        125: 0x04,
        250: 0x05,
        500: 0x06,
    }

    RETENTION_LIST_ADDRESS = 0x029F
    MAX_RETENTION_REGISTERS = 4

    def get_retention_registers(self):
        """Return the register addresses configured for retention."""
        data = self.read_register(self.RETENTION_LIST_ADDRESS, 9)
        count = data[0]

        if count > self.MAX_RETENTION_REGISTERS:
            raise RuntimeError("Invalid register retention count")

        return tuple(
            (data[1 + i * 2] << 8) | data[2 + i * 2]
            for i in range(count)
        )

    def add_retention_registers(self, *addresses):
        """Append unique registers to the hardware retention list."""
        data = bytearray(
            self.read_register(self.RETENTION_LIST_ADDRESS, 9)
        )

        initial_count = data[0]

        if initial_count > self.MAX_RETENTION_REGISTERS:
            raise RuntimeError("Invalid register retention count")

        existing = [
            (data[1 + i * 2] << 8) | data[2 + i * 2]
            for i in range(initial_count)
        ]

        for address in addresses:
            if not 0 <= address <= 0xFFFF:
                raise ValueError("Invalid register address")

            if address in existing:
                continue

            if data[0] >= self.MAX_RETENTION_REGISTERS:
                raise RuntimeError("Register retention list full")

            offset = 1 + data[0] * 2

            data[offset] = (address >> 8) & 0xFF
            data[offset + 1] = address & 0xFF
            data[0] += 1

            existing.append(address)

        if data[0] != initial_count:
            self.write_register(
                self.RETENTION_LIST_ADDRESS,
                data,
            )

        return tuple(existing)

    def init_retention_list(self):
        """Retain registers used by Semtech silicon workarounds."""
        return self.add_retention_registers(
            0x08AC,  # RX gain
            0x0889,  # TX modulation
            0x0736,  # IQ polarity
        )

    def stop_rtc(self):
        """Stop the radio RTC and clear its timeout event.

        Semtech silicon workaround for reception sequences
        with an active hardware timeout.
        """
        self.write_register(0x0902, b"\x00")
        self.update_register(0x0944, 0x02, 0x02)

    def configure_tx_clamp(self):
        """Apply the SX1262 PA clamp erratum for antenna mismatch."""
        return self.update_register(0x08D8, 0x1E, 0x1E)

    def update_register(self, address, mask, value):
        """Update selected bits of an 8-bit register."""
        if not 0 <= mask <= 0xFF:
            raise ValueError("Invalid register mask")

        if not 0 <= value <= 0xFF:
            raise ValueError("Invalid register value")

        current = self.read_register(address, 1)[0]
        updated = (current & ~mask) | (value & mask)

        self.write_register(address, bytes([updated]))

        return updated

    def set_modulation_params(
        self,
        spreading_factor=7,
        bandwidth=125,
        coding_rate=5,
        ldro=None,
    ):
        if spreading_factor not in range(5, 13):
            raise ValueError("Spreading factor must be 5-12")

        if bandwidth not in self.LORA_BANDWIDTHS:
            raise ValueError("Unsupported LoRa bandwidth")

        if coding_rate not in range(5, 9):
            raise ValueError("Coding rate must be 5-8")

        symbol_ms = (2 ** spreading_factor) / bandwidth

        if ldro is None:
            ldro = symbol_ms >= 16.0

        self.write_command(0x8B, bytes([
            spreading_factor,
            self.LORA_BANDWIDTHS[bandwidth],
            coding_rate - 4,
            int(bool(ldro)),
        ]))

        self.spreading_factor = spreading_factor
        self.bandwidth = bandwidth
        self.coding_rate = coding_rate
        self.ldro = bool(ldro)

        # Semtech SX1261/2 errata: 500 kHz modulation quality.
        self.update_register(
            0x0889,
            0x04,
            0x00 if bandwidth == 500 else 0x04,
        )

    @property
    def symbol_duration_ms(self):
        return (2 ** self.spreading_factor) / self.bandwidth

    RAMP_TIMES = {
        10: 0x00,
        20: 0x01,
        40: 0x02,
        80: 0x03,
        200: 0x04,
        800: 0x05,
        1700: 0x06,
        3400: 0x07,
    }

    @classmethod
    def _tx_parameters(cls, power, ramp_time_us):
        """Validate and encode SetTxParams arguments."""
        if not -9 <= power <= 22 or int(power) != power:
            raise ValueError("tx_power must be an integer from -9 to 22")

        if ramp_time_us not in cls.RAMP_TIMES:
            raise ValueError("Unsupported PA ramp time")

        return bytes([
            int(power) & 0xFF,
            cls.RAMP_TIMES[ramp_time_us],
        ])

    def set_tx_params(self, power, ramp_time_us=200):
        """Configure transmit power and PA ramp time."""
        params = self._tx_parameters(power, ramp_time_us)
        self.write_command(0x8E, params)

    def configure_lora(
        self,
        frequency=915,
        power=0,
        tcxo_voltage=1.8,
        dio2_rf_switch=True,
        spreading_factor=7,
        bandwidth=125,
        coding_rate=5,
        preamble_length=8,
        crc=True,
        sync_word=0x1424,
        ldro=None,
        invert_iq=False,
        tcxo_delay_ms=5,
        ramp_time_us=200,
    ):
        self._tx_parameters(power, ramp_time_us)

        if tcxo_voltage is not None:
            self._tcxo_parameters(tcxo_voltage, tcxo_delay_ms)

        minimum_preamble = 10 if spreading_factor <= 6 else 8

        if not minimum_preamble <= preamble_length <= 65535:
            raise ValueError("Invalid preamble length")

        if not 0 <= sync_word <= 0xFFFF:
            raise ValueError("Invalid sync word")

        self.preamble_length = preamble_length
        self.crc = bool(crc)
        self.invert_iq = bool(invert_iq)

        self.reset()
        self.standby()

        # Preserve registers used by Semtech silicon workarounds.
        self.init_retention_list()

        # Semtech SX1262 errata: optimize PA clamping threshold.
        self.configure_tx_clamp()

        if tcxo_voltage is not None:
            self.set_tcxo(tcxo_voltage, delay_ms=tcxo_delay_ms)

        self.clear_device_errors()

        self.standby(self.STDBY_XOSC)
        self.standby()

        self.calibrate()
        self.set_packet_type(self.PACKET_TYPE_LORA)
        self.calibrate_image(frequency)
        self.set_frequency(frequency)

        self.set_rf_switch(dio2_rf_switch)

        # Standard SX1262 PA configuration.
        # Matches the default Heltec board configuration.
        # SetTxParams controls the requested output power.
        self.write_command(
            0x95, b"\x04\x07\x00\x01"
        )

        # Requested output power and PA ramp time.
        self.set_tx_params(power, ramp_time_us)

        self.set_modulation_params(
            spreading_factor=spreading_factor,
            bandwidth=bandwidth,
            coding_rate=coding_rate,
            ldro=ldro,
        )

        self.write_register(
            0x0740, sync_word.to_bytes(2, "big")
        )

        # TX and RX buffer base addresses.
        self.write_command(0x8F, b"\x00\x00")

        self.set_packet_params(255)

        self.set_irq_mask(
            self.IRQ_TX_DONE
            | self.IRQ_RX_DONE
            | self.IRQ_HEADER_ERROR
            | self.IRQ_CRC_ERROR
            | self.IRQ_TIMEOUT
        )

        self.clear_irq()

        errors = self.get_device_errors()

        if errors:
            raise RuntimeError(
                "Radio configuration errors: 0x%04X" % errors
            )

    def set_packet_params(self, payload_length):
        if not 0 <= payload_length <= 255:
            raise ValueError("Invalid payload length")

        # Configurable preamble, CRC and IQ polarity.
        # Explicit packet header.
        self.write_command(0x8C, bytes([
            (self.preamble_length >> 8) & 0xFF,
            self.preamble_length & 0xFF,
            0x00,
            payload_length,
            int(self.crc),
            int(self.invert_iq),
        ]))

        # Semtech SX1261/2 errata: IQ polarity configuration.
        self.update_register(
            0x0736,
            0x04,
            0x00 if self.invert_iq else 0x04,
        )

    def set_irq_mask(self, mask):
        encoded = mask.to_bytes(2, "big")

        self.write_command(
            0x08,
            encoded + encoded + b"\x00\x00\x00\x00",
        )

    def get_irq(self):
        return int.from_bytes(
            self.read_command(0x12, 2), "big"
        )

    def clear_irq(self, mask=IRQ_ALL):
        self.write_command(
            0x02, mask.to_bytes(2, "big")
        )

    def write_buffer(self, data, offset=0):
        self.transfer(
            bytes([0x0E, offset]) + bytes(data)
        )

    def read_buffer(self, offset, length):
        response = self.transfer(
            bytes([0x1E, offset, 0x00]) + bytes(length)
        )

        return bytes(response[3:])

    def wait_irq(self, mask, timeout):
        deadline = time.monotonic() + timeout

        while time.monotonic() < deadline:
            irq = self.get_irq()

            if irq & mask:
                return irq

            time.sleep(0.005)

        return 0

    def send(self, payload, timeout=3, *, keep_listening=False):
        payload = bytes(payload)

        self.standby()
        self.set_packet_params(len(payload))
        self.write_buffer(payload)
        self.clear_irq()

        ticks = min(int(timeout * 64000), 0xFFFFFE)

        self.write_command(
            0x83, ticks.to_bytes(3, "big")
        )

        try:
            irq = self.wait_irq(
                self.IRQ_TX_DONE | self.IRQ_TIMEOUT,
                timeout + 0.5,
            )

            if not irq & self.IRQ_TX_DONE:
                raise RuntimeError(
                    "TX failed, IRQ=0x%04X" % irq
                )

            return irq

        finally:
            self.standby()
            self.clear_irq()

            if keep_listening:
                self.listen()

    def receive(self, timeout=10):
        self.standby()
        self.set_packet_params(255)
        self.clear_irq()

        ticks = min(int(timeout * 64000), 0xFFFFFE)

        self.write_command(
            0x82, ticks.to_bytes(3, "big")
        )

        try:
            irq = self.wait_irq(
                self.IRQ_RX_DONE
                | self.IRQ_HEADER_ERROR
                | self.IRQ_CRC_ERROR
                | self.IRQ_TIMEOUT,
                timeout + 0.5,
            )

            if irq & (
                self.IRQ_HEADER_ERROR | self.IRQ_CRC_ERROR
            ):
                raise RuntimeError(
                    "RX error, IRQ=0x%04X" % irq
                )

            if not irq & self.IRQ_RX_DONE:
                return None

            return self._read_packet()

        finally:
            self.standby()

            try:
                # Semtech errata: clean up the timed RX RTC.
                self.stop_rtc()
            finally:
                self.clear_irq()


    def idle(self):
        """Enter standby mode."""
        self.standby()

    @property
    def listening(self):
        """Whether continuous reception is active."""
        return self._listening

    def listen(self):
        """Enter continuous LoRa reception.

        Calling this while already listening preserves
        any pending received packet.
        """
        if self._listening:
            return

        self.standby()
        self.set_packet_params(255)
        self.clear_irq()

        # 0xFFFFFF selects continuous hardware RX.
        self.write_command(0x82, b"\xFF\xFF\xFF")
        self._listening = True

    def rx_done(self):
        """Return whether a receive-complete IRQ is pending."""
        return bool(self.get_irq() & self.IRQ_RX_DONE)

    def tx_done(self):
        """Return whether a transmit-complete IRQ is pending."""
        return bool(self.get_irq() & self.IRQ_TX_DONE)

    def crc_error(self):
        """Return whether a CRC error IRQ is pending."""
        return bool(self.get_irq() & self.IRQ_CRC_ERROR)

    def _read_packet(self):
        """Retrieve the received payload and signal metrics."""
        length, offset = self.read_command(0x13, 2)
        payload = self.read_buffer(offset, length)

        status = self.read_command(0x14, 3)

        rssi = -status[0] / 2

        snr_raw = status[1]
        if snr_raw >= 128:
            snr_raw -= 256

        snr = snr_raw / 4

        self.last_rssi = rssi
        self.last_snr = snr

        return payload, rssi, snr

    def poll_receive(self):
        """Retrieve a pending raw packet without waiting.

        Returns (payload, rssi, snr) or None.
        Continuous reception remains enabled.
        """
        if not self._listening:
            raise RuntimeError("Radio is not listening")

        # Avoid an SPI transaction when no IRQ is pending.
        if not self.dio1.value:
            return None

        irq = self.get_irq()

        if irq & self.IRQ_CRC_ERROR:
            self.crc_error_count += 1

        if irq & self.IRQ_HEADER_ERROR:
            self.header_error_count += 1

        if irq & (
            self.IRQ_CRC_ERROR | self.IRQ_HEADER_ERROR
        ):
            self.clear_irq(irq & self.IRQ_ALL)
            return None

        if irq & self.IRQ_RX_DONE:
            packet = self._read_packet()
            self.clear_irq(irq & self.IRQ_ALL)
            return packet

        if irq:
            self.clear_irq(irq & self.IRQ_ALL)

        return None


    @property
    def sleeping(self):
        """Whether the radio is in warm sleep."""
        return self._sleeping

    def sleep(self):
        """Enter sleep with LoRa configuration retained."""
        if self._sleeping:
            return

        self.standby()
        self.clear_irq()

        self.write_command(0x84, bytes([0x04]))

    def wakeup(self):
        """Wake the radio using the falling edge of NSS."""
        if not self._sleeping:
            return

        deadline = time.monotonic() + self.timeout

        while not self.spi.try_lock():
            if time.monotonic() >= deadline:
                raise TimeoutError("SPI lock timeout during wakeup")

            time.sleep(0.001)

        try:
            self.spi.configure(
                baudrate=self.baudrate,
                polarity=0,
                phase=0,
            )

            # NSS must fall before waiting for BUSY.
            self.cs.value = False

            try:
                time.sleep(0.001)
                self.wait_busy()

                # Complete a GetStatus transaction.
                response = bytearray(2)
                self.spi.write_readinto(
                    bytes([0xC0, 0x00]),
                    response,
                )
            finally:
                self.cs.value = True

        finally:
            self.spi.unlock()

        self.wait_busy()

        self._sleeping = False
        self._listening = False

        # TCXO-equipped radios may report XOSC_START_ERR
        # immediately after warm sleep. Observed on both
        # Heltec Wireless Paper test units.
        #
        # Do not suppress unrelated hardware errors.
        errors = self.get_device_errors()

        if errors == 0x0020 and self._tcxo_enabled:
            self.wakeup_xosc_error_count += 1
            self.clear_device_errors()
            errors = self.get_device_errors()

        if errors:
            raise RuntimeError(
                "Radio wakeup errors: 0x%04X" % errors
            )



class SX1262:
    """CircuitPython SX1262 radio with an RFM9x-style interface.

    The underlying SX126x instance handles hardware operations.
    """

    bw_bins = (
        7800,
        10400,
        15600,
        20800,
        31250,
        41700,
        62500,
        125000,
        250000,
        500000,
    )

    def __init__(
        self,
        spi,
        cs,
        reset,
        frequency,
        *,
        busy,
        dio1,
        preamble_length=8,
        baudrate=2_000_000,
        crc=True,
        tcxo_voltage=1.8,
        dio2_rf_switch=True,
        tx_power=0,
        invert_iq=False,
        tcxo_delay_ms=5,
        ramp_time_us=200,
    ):
        SX126x._tx_parameters(tx_power, ramp_time_us)

        self._radio = SX126x(
            spi=spi,
            cs=cs,
            reset=reset,
            busy=busy,
            dio1=dio1,
            baudrate=baudrate,
        )

        self._frequency_mhz = float(frequency)
        self._tx_power = int(tx_power)
        self._tcxo_voltage = tcxo_voltage
        self._tcxo_delay_ms = tcxo_delay_ms
        self._ramp_time_us = ramp_time_us
        self._dio2_rf_switch = dio2_rf_switch

        try:
            self._radio.configure_lora(
                frequency=self._frequency_mhz,
                power=self._tx_power,
                tcxo_voltage=tcxo_voltage,
                tcxo_delay_ms=tcxo_delay_ms,
                ramp_time_us=ramp_time_us,
                dio2_rf_switch=dio2_rf_switch,
                preamble_length=preamble_length,
                crc=crc,
                invert_iq=invert_iq,
            )
        except Exception:
            self._radio.deinit()
            raise

        # RFM9x-compatible application defaults.
        self.receive_timeout = 0.5
        self.xmit_timeout = 2.0
        self.ack_wait = 0.5
        self.ack_retries = 5
        self.ack_delay = None

        self.node = 0xFF
        self.destination = 0xFF
        self.identifier = 0
        self.flags = 0

        self.sequence_number = 0
        self.seen_ids = bytearray(256)
        self._seen_valid = bytearray(256)

    @property
    def raw_radio(self):
        """Access the underlying native SX126x driver."""
        return self._radio

    def deinit(self):
        try:
            self._radio.idle()
        finally:
            self._radio.deinit()

    def idle(self):
        self._radio.idle()

    def listen(self):
        self._radio.listen()

    def rx_done(self):
        return self._radio.rx_done()

    def tx_done(self):
        return self._radio.tx_done()

    def crc_error(self):
        return self._radio.crc_error()

    @property
    def listening(self):
        return self._radio.listening

    @property
    def last_rssi(self):
        return self._radio.last_rssi

    @property
    def last_snr(self):
        return self._radio.last_snr

    @property
    def crc_error_count(self):
        return self._radio.crc_error_count

    @property
    def rssi(self):
        status = self._radio.read_command(0x14, 3)
        return -status[0] / 2

    @property
    def snr(self):
        status = self._radio.read_command(0x14, 3)
        value = status[1]

        if value >= 128:
            value -= 256

        return value / 4

    @property
    def frequency_mhz(self):
        return self._frequency_mhz

    @frequency_mhz.setter
    def frequency_mhz(self, value):
        value = float(value)
        was_listening = self.listening

        self.idle()

        try:
            self._radio.calibrate_image(value)
            self._radio.set_frequency(value)
            self._frequency_mhz = value
        finally:
            if was_listening:
                self.listen()

    @property
    def tx_power(self):
        return self._tx_power

    @tx_power.setter
    def tx_power(self, value):
        self._set_tx_configuration(value, self._ramp_time_us)

    @property
    def ramp_time_us(self):
        """PA ramp time in microseconds."""
        return self._ramp_time_us

    @ramp_time_us.setter
    def ramp_time_us(self, value):
        self._set_tx_configuration(self._tx_power, value)

    def _set_tx_configuration(self, power, ramp_time_us):
        self._radio._tx_parameters(power, ramp_time_us)

        was_listening = self.listening
        self.idle()

        try:
            self._radio.set_tx_params(power, ramp_time_us)
            self._tx_power = int(power)
            self._ramp_time_us = ramp_time_us
        finally:
            if was_listening:
                self.listen()

    def _set_modulation(self, sf=None, bw=None, cr=None):
        radio = self._radio

        if sf is None:
            sf = radio.spreading_factor

        if bw is None:
            bw = radio.bandwidth

        if cr is None:
            cr = radio.coding_rate

        if sf <= 6 and radio.preamble_length < 10:
            raise ValueError(
                "SF5 and SF6 require a preamble of at least 10 symbols"
            )

        was_listening = self.listening
        self.idle()

        try:
            radio.set_modulation_params(
                spreading_factor=sf,
                bandwidth=bw,
                coding_rate=cr,
            )
        finally:
            if was_listening:
                self.listen()

    @property
    def spreading_factor(self):
        return self._radio.spreading_factor

    @spreading_factor.setter
    def spreading_factor(self, value):
        value = min(max(int(value), 5), 12)
        self._set_modulation(sf=value)

    @property
    def signal_bandwidth(self):
        return int(round(self._radio.bandwidth * 1000))

    @signal_bandwidth.setter
    def signal_bandwidth(self, value):
        selected = self.bw_bins[-1]

        for cutoff in self.bw_bins:
            if value <= cutoff:
                selected = cutoff
                break

        self._set_modulation(bw=selected / 1000)

    @property
    def coding_rate(self):
        return self._radio.coding_rate

    @coding_rate.setter
    def coding_rate(self, value):
        value = min(max(int(value), 5), 8)
        self._set_modulation(cr=value)

    @property
    def preamble_length(self):
        return self._radio.preamble_length

    @preamble_length.setter
    def preamble_length(self, value):
        value = int(value)
        minimum = 10 if self.spreading_factor <= 6 else 8

        if not minimum <= value <= 65535:
            raise ValueError("Invalid preamble length")

        was_listening = self.listening
        self.idle()

        try:
            self._radio.preamble_length = value
            self._radio.set_packet_params(255)
        finally:
            if was_listening:
                self.listen()

    @property
    def invert_iq(self):
        """Whether LoRa IQ polarity is inverted."""
        return self._radio.invert_iq

    @invert_iq.setter
    def invert_iq(self, value):
        was_listening = self.listening
        self.idle()

        try:
            self._radio.invert_iq = bool(value)
            self._radio.set_packet_params(255)
        finally:
            if was_listening:
                self.listen()

    @property
    def enable_crc(self):
        return self._radio.crc

    @enable_crc.setter
    def enable_crc(self, value):
        was_listening = self.listening
        self.idle()

        try:
            self._radio.crc = bool(value)
            self._radio.set_packet_params(255)
        finally:
            if was_listening:
                self.listen()

    @property
    def ldro(self):
        """Current low data rate optimization state."""
        return self._radio.ldro

    @property
    def symbol_duration_ms(self):
        return self._radio.symbol_duration_ms

    MAX_PACKET_LENGTH = 255
    HEADER_LENGTH = 4
    MAX_PAYLOAD_LENGTH = 251
    BROADCAST_ADDRESS = 0xFF
    FLAGS_ACK = 0x80
    FLAGS_RETRY = 0x40

    def send(
        self,
        data,
        *,
        keep_listening=False,
        destination=None,
        node=None,
        identifier=None,
        flags=None,
    ):
        """Transmit a RadioHead-compatible packet.

        Returns True on success or False on TX timeout.
        """
        data = bytes(data)

        if not 0 < len(data) <= self.MAX_PAYLOAD_LENGTH:
            raise ValueError(
                "Payload must contain 1-251 bytes"
            )

        header = bytes([
            self.destination if destination is None else destination,
            self.node if node is None else node,
            self.identifier if identifier is None else identifier,
            self.flags if flags is None else flags,
        ])

        try:
            self._radio.send(
                header + data,
                timeout=self.xmit_timeout,
                keep_listening=keep_listening,
            )
        except RuntimeError as exc:
            if str(exc).startswith("TX failed, IRQ="):
                return False
            raise

        return True

    def receive(
        self,
        *,
        keep_listening=True,
        with_header=False,
        with_ack=False,
        timeout=None,
    ):
        """Receive a RadioHead-compatible packet.

        Returns a bytearray or None.
        """
        if timeout is None:
            timeout = self.receive_timeout

        if timeout < 0:
            raise ValueError("Timeout cannot be negative")

        self.listen()
        deadline = time.monotonic() + timeout

        try:
            while True:
                result = self._radio.poll_receive()

                if result is not None:
                    payload, rssi, snr = result

                    if len(payload) >= 5:
                        addressed_to_us = (
                            self.node == self.BROADCAST_ADDRESS
                            or payload[0] == self.BROADCAST_ADDRESS
                            or payload[0] == self.node
                        )

                        if addressed_to_us:
                            accepted = True

                            if with_ack:
                                accepted = self._acknowledge(payload)

                            if accepted:
                                if with_header:
                                    return bytearray(payload)

                                return bytearray(payload[4:])

                if time.monotonic() >= deadline:
                    return None

                time.sleep(0.005)

        finally:
            if not keep_listening:
                self.idle()


    def _acknowledge(self, packet):
        """Acknowledge a datagram and detect duplicate retries."""
        destination, source, identifier, flags = packet[:4]

        # Never acknowledge ACKs or broadcasts.
        if flags & self.FLAGS_ACK:
            return True

        if destination == self.BROADCAST_ADDRESS:
            return True

        if self.ack_delay is not None:
            time.sleep(self.ack_delay)

        self.send(
            b"!",
            destination=source,
            node=destination,
            identifier=identifier,
            flags=flags | self.FLAGS_ACK,
            keep_listening=True,
        )

        duplicate = (
            bool(flags & self.FLAGS_RETRY)
            and self._seen_valid[source]
            and self.seen_ids[source] == identifier
        )

        self.seen_ids[source] = identifier
        self._seen_valid[source] = 1

        return not duplicate

    def send_with_ack(self, data):
        """Send a reliable RadioHead datagram.

        Returns True when acknowledged, or False when
        all transmission attempts have been exhausted.
        """
        self.sequence_number = (
            self.sequence_number + 1
        ) & 0xFF

        self.identifier = self.sequence_number

        attempts = max(1, int(self.ack_retries))
        original_flags = self.flags & 0x0F

        destination = self.destination
        source = self.node

        try:
            for attempt in range(attempts):
                flags = original_flags

                if attempt:
                    flags |= self.FLAGS_RETRY

                sent = self.send(
                    data,
                    destination=destination,
                    node=source,
                    identifier=self.identifier,
                    flags=flags,
                    keep_listening=True,
                )

                if sent:
                    if destination == self.BROADCAST_ADDRESS:
                        return True

                    deadline = time.monotonic() + self.ack_wait

                    while time.monotonic() < deadline:
                        remaining = deadline - time.monotonic()

                        packet = self.receive(
                            timeout=max(0, remaining),
                            with_header=True,
                        )

                        if packet is None:
                            break

                        if (
                            packet[3] & self.FLAGS_ACK
                            and packet[0] == source
                            and packet[1] == destination
                            and packet[2] == self.identifier
                        ):
                            return True

                if attempt + 1 < attempts:
                    time.sleep(
                        self.ack_wait
                        * (1 + random.random())
                    )

            return False

        finally:
            self.flags = original_flags


    @property
    def sleeping(self):
        return self._radio.sleeping

    def sleep(self):
        """Enter low-power sleep with configuration retained."""
        self._radio.sleep()

    def wakeup(self):
        """Return from sleep to standby."""
        self._radio.wakeup()
