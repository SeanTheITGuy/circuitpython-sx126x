# CircuitPython SX126x

Native CircuitPython driver for Semtech SX126x LoRa radios, with an SX1262-focused high-level API inspired by Adafruit's RFM9x library.

Developed and extensively tested on two Heltec Wireless Paper boards running CircuitPython 11.0.1, with additional cross-board communication verified on a Heltec Vision Master E290 running the same firmware. Supports raw LoRa packets, continuous reception, RadioHead-style addressing, reliable datagrams, warm sleep and configurable radio parameters. No MicroPython compatibility layer or external Python libraries are required by the driver.

> **Development status:** Hardware-tested development library. SX1262 operation on the Heltec Wireless Paper is verified, and basic bidirectional communication with the Heltec Vision Master E290 has been demonstrated without driver changes. Other boards and interoperability with SX127x radios remain unverified. This is not a LoRaWAN stack or an official Adafruit library.

## Contents

- [Features](#features)
- [Installation](#installation)
- [Hardware and wiring](#hardware-and-wiring)
- [Quick start](#quick-start)
- [Radio configuration](#radio-configuration)
- [Reliable datagrams](#reliable-datagrams)
- [Native radio interface](#native-radio-interface)
- [API reference](#api-reference)
- [Field tester](#field-tester)
- [Troubleshooting](#troubleshooting)
- [Development and testing](#development-and-testing)
- [Limitations](#limitations)
- [References and licensing](#references-and-licensing)

## Features

- Native `busio.SPI` and `digitalio` interfaces.
- Explicit-header LoRa packets with configurable frequency, spreading factor, bandwidth, coding rate, preamble, CRC and IQ polarity.
- Raw packets up to 255 bytes; RadioHead-framed application payloads up to 251 bytes.
- Blocking transmit and receive, plus continuous RX with nonblocking polling.
- Packet RSSI and SNR reporting.
- RadioHead-style four-byte headers, address filtering, broadcast, acknowledgements, retries and duplicate suppression.
- Warm sleep with automatic wakeup and register retention.
- Configurable TCXO voltage/startup delay, DIO2 RF switch control, PA ramp and nominal TX power.
- SX1262 silicon workarounds for TX modulation, IQ polarity, PA clamp and timed RX cleanup.
- Standalone e-paper link tester for Heltec Wireless Paper and Vision Master E290 (radio operation verified on both).

## Installation

Install [CircuitPython](https://circuitpython.org/downloads) for your board. CircuitPython 11.0.1 is the tested version; older versions are not currently qualified.

Clone or [download this repository](https://github.com/SeanTheITGuy/circuitpython-sx126x).

```sh
git clone https://github.com/SeanTheITGuy/circuitpython-sx126x.git
```

Copy `sx126x.py` into the board's `lib` directory so it can be imported as `sx126x`:

```text
CIRCUITPY/
├── code.py
└── lib/
    └── sx126x.py
```

On boards exposing a CIRCUITPY drive, ordinary file copying is sufficient. On UART-only boards such as the tested Wireless Paper setup, use the repository's serial deployment utility or another CircuitPython-compatible filesystem transfer method.

The driver uses built-in CircuitPython modules only. The host-side test tools require Python 3 and `pyserial`.

This repository is not assumed to be distributed through the CircuitPython Community Bundle or PyPI. Install directly from the repository until a packaged release is available.

## Hardware and wiring

| Hardware | Status |
| --- | --- |
| Heltec Wireless Paper (ESP32-S3 / SX1262) | Tested on two boards |
| Heltec Vision Master E290 (ESP32-S3 / SX1262) | Basic bidirectional communication verified with Wireless Paper; full regression not run |
| Other SX1262 modules | Not yet verified |
| SX1261 / SX1268 | Not qualified; PA configuration is SX1262-specific |
| SX127x / RFM9x | Different hardware; not driven by this library |

The radio requires SPI, chip select, reset, BUSY and DIO1. Use the module's documented supply voltage, logic levels and RF switch/oscillator configuration. Attach a suitable antenna before transmitting.

### Heltec Wireless Paper

| Signal | CircuitPython board alias | ESP32-S3 GPIO |
| --- | --- | ---: |
| SCK | `board.LORA_SCK` | 9 |
| MOSI | `board.LORA_MOSI` | 10 |
| MISO | `board.LORA_MISO` | 11 |
| NSS / CS | `board.LORA_CS` | 8 |
| RESET | `board.LORA_RESET` | 12 |
| BUSY | `board.LORA_BUSY` | 13 |
| DIO1 | `board.LORA_DIO1` | 14 |

The tested configuration uses DIO3-controlled TCXO at 1.8 V with 5 ms startup delay and DIO2-controlled RF switching. These are board-specific settings, not universal SX126x defaults. Modules with external TXEN/RXEN control may require additional integration.

### Heltec Vision Master E290

The E290 exposes the same seven `board.LORA_*` aliases used in the Wireless Paper examples. It also exposes `board.LORA_SPI`. The existing driver and field tester communicated successfully with a Wireless Paper using the same radio configuration, without driver modifications. The E290 exposes a native USB CIRCUITPY drive, allowing direct installation of `lib/sx126x.py` and `code.py`. The E290 oscillator configuration has not been independently audited; the full hardware regression was performed on Wireless Paper units only.

## Quick start

The high-level `SX1262` class provides an RFM9x-style interface. Put the following initialization in `code.py` on both compatible Heltec boards:

```python
import board
import busio
from sx126x import SX1262

spi = busio.SPI(board.LORA_SCK,
                MOSI=board.LORA_MOSI,
                MISO=board.LORA_MISO)
radio = SX1262(spi, board.LORA_CS, board.LORA_RESET, 915,
               busy=board.LORA_BUSY, dio1=board.LORA_DIO1,
               tx_power=0, tcxo_voltage=1.8, tcxo_delay_ms=5)
```

Use a frequency appropriate to your hardware and local radio regulations. The examples use 915 MHz for the tested North American hardware.

### Transmitter

Append to the initialization above on the first board:

```python
import time

radio.node = 1
radio.destination = 2
while True:
    print("Sent:", radio.send(b"Hello from CircuitPython!"))
    time.sleep(3)
```

### Receiver

Append on the second board:

```python
radio.node = 2
while True:
    packet = radio.receive(timeout=1.0)
    if packet is not None:
        print(bytes(packet))
        print("RSSI:", radio.last_rssi, "dBm")
        print("SNR:", radio.last_snr, "dB")
```

Both radios must use compatible frequency, modulation, sync word, IQ polarity and packet settings. Raw and RadioHead-framed examples use different application packet formats.

## Radio configuration

### High-level constructor

```python
SX1262(spi, cs, reset, frequency, *, busy, dio1,
       preamble_length=8, baudrate=2_000_000, crc=True,
       tcxo_voltage=1.8, dio2_rf_switch=True, tx_power=0,
       invert_iq=False, tcxo_delay_ms=5, ramp_time_us=200)
```

`frequency` is in MHz. GPIO arguments may be board pins or existing `digitalio.DigitalInOut` objects. The driver owns GPIO objects it creates, but not the caller's SPI object or externally supplied GPIO objects.

| Property / setting | Default | Supported configuration |
| --- | --- | --- |
| `frequency_mhz` | Constructor argument | Supported calibration bands below |
| `tx_power` | 0 dBm | Integer -9 through +22 dBm, nominal |
| `spreading_factor` | 7 | 5–12; SF5/6 require preamble ≥10 |
| `signal_bandwidth` | 125000 Hz | Discrete bandwidths below |
| `coding_rate` | 5 | 5–8, representing 4/5 through 4/8 |
| `preamble_length` | 8 | 8–65535 (minimum 10 at SF5/6) |
| `enable_crc` | True | Boolean |
| `invert_iq` | False | Boolean |
| `ramp_time_us` | 200 | 10, 20, 40, 80, 200, 800, 1700, 3400 |
| `tcxo_voltage` (constructor) | 1.8 V | 1.6, 1.7, 1.8, 2.2, 2.4, 2.7, 3.0, 3.3 V; `None` skips TCXO setup |
| `tcxo_delay_ms` (constructor) | 5 ms | Startup delay encoded in 15.625 µs ticks |
| `dio2_rf_switch` (constructor) | True | Boolean |
| `ldro` | Automatic | Read-only high-level property |
| `symbol_duration_ms` | 1.024 | Read-only, derived from SF and bandwidth |

The high-level bandwidth property uses **Hz**; the native modulation API uses **kHz**. Available high-level bandwidths are 7800, 10400, 15600, 20800, 31250, 41700, 62500, 125000, 250000 and 500000 Hz. The high-level setter rounds up to an available bandwidth within its supported range.

```python
radio.preamble_length = 16
radio.spreading_factor = 9
radio.signal_bandwidth = 250_000
radio.coding_rate = 6
radio.tx_power = 5
radio.ramp_time_us = 200
```

Set the longer preamble before selecting SF5 or SF6. Low-data-rate optimization (LDRO) is automatically selected when symbol duration is at least 16 ms, unless explicitly overridden in the native API.

The native image calibration helper currently recognizes 430–440, 470–510, 779–787, 863–870 and 902–928 MHz. This does not establish antenna compatibility, regulatory permission or RF performance throughout those bands.

The full power command range has been verified on both test boards, but absolute RF output and maximum-power transmissions have not been measured. Keep the conservative 0 dBm default unless your hardware, antenna, power supply and applicable regulations permit higher settings.

## Reliable datagrams

Use the same initialization as in Quick start. The sender and receiver must have distinct unicast node addresses.

Sender:

```python
radio.node = 1
radio.destination = 2
radio.ack_wait = 0.5
radio.ack_retries = 5
print(radio.send_with_ack(b"Reliable message"))
```

Receiver:

```python
radio.node = 2
radio.ack_delay = 0.05
while True:
    packet = radio.receive(with_ack=True, timeout=1.0)
    if packet is not None:
        print(bytes(packet))
```

`send_with_ack()` returns a boolean indicating whether the transmission was acknowledged (or transmitted successfully for broadcast). The receiver must use `with_ack=True` to generate acknowledgements. Retries carry the retry flag and duplicate retry packets are suppressed by the receiving application interface. Broadcast packets are not acknowledged.

The default ACK wait is not suitable for every modulation profile; increase it for long-airtime packets or slower settings. ACK handling is synchronous and does not provide a general-purpose incoming message queue.

### RadioHead framing

| Byte | Meaning |
| --- | --- |
| 0 | Destination |
| 1 | Source |
| 2 | Identifier |
| 3 | Flags |
| 4 onward | Application payload (1–251 bytes) |

Broadcast address: `0xFF`. ACK flag: `0x80`. Retry flag: `0x40`. Use the low four bits for application flags with reliable datagrams. The default private LoRa sync word is `0x1424`.

This framing is designed to be compatible with RFM9x-style applications; actual cross-radio interoperability has not yet been demonstrated. It is not encryption or authentication.

## Native radio interface

Use `SX126x` for direct packets without RadioHead headers, explicit radio configuration and access to chip commands.

```python
import board
import busio
from sx126x import SX126x

spi = busio.SPI(board.LORA_SCK, MOSI=board.LORA_MOSI,
                MISO=board.LORA_MISO)
radio = SX126x(spi=spi, cs=board.LORA_CS,
               reset=board.LORA_RESET, busy=board.LORA_BUSY,
               dio1=board.LORA_DIO1)
radio.configure_lora(frequency=915, power=0,
                     tcxo_voltage=1.8, tcxo_delay_ms=5,
                     spreading_factor=7, bandwidth=125,
                     coding_rate=5)
```

Send on one board:

```python
radio.send(b"Raw LoRa packet")
```

Receive on the other:

```python
packet = radio.receive(timeout=10)
if packet is not None:
    payload, rssi, snr = packet
    print(payload, rssi, snr)
```

For cooperative applications, use continuous RX:

```python
import time

radio.listen()
while True:
    packet = radio.poll_receive()
    if packet is not None:
        payload, rssi, snr = packet
        print(payload, rssi, snr)
    # Service buttons, sensors or other application work here.
    time.sleep(0.005)
```

`poll_receive()` returns `None` when no valid packet is ready. Continuous RX remains active until explicitly stopped or interrupted by a transmission. Use `send(payload, keep_listening=True)` to return to continuous reception after TX.

## API reference

### `SX1262` high-level interface

| Method | Behaviour |
| --- | --- |
| `send(data, *, keep_listening=False, destination=None, node=None, identifier=None, flags=None)` | Sends framed payload; returns bool. Header overrides are per packet. |
| `receive(*, keep_listening=True, with_header=False, with_ack=False, timeout=None)` | Returns bytearray or None; optionally includes header and handles ACKs. Timeout 0 polls once. |
| `send_with_ack(data)` | Sends with sequence identifier and retries; returns bool. |
| `listen()` | Starts continuous RX. |
| `idle()` | Enters standby. |
| `sleep()` | Enters warm sleep. |
| `wakeup()` | Explicitly wakes a sleeping radio. |
| `rx_done()`, `tx_done()`, `crc_error()` | Inspect current IRQ state; completed operations may already have cleared IRQs. |
| `deinit()` | Releases driver-owned GPIO resources. |

| Attribute | Meaning / default |
| --- | --- |
| `node`, `destination` | Local and destination addresses; both default to 255 |
| `identifier`, `flags` | Header fields; default 0 |
| `receive_timeout` | 0.5 seconds |
| `xmit_timeout` | 2 seconds |
| `ack_wait` | 0.5 seconds |
| `ack_retries` | 5 attempts; at least one attempt |
| `ack_delay` | None; optional delay before sending ACK |
| `last_rssi`, `last_snr` | Metrics of last received packet, dBm and dB |
| `rssi`, `snr` | Radio packet-status readings |
| `listening`, `sleeping` | Current driver state |
| `crc_error_count` | Count of CRC errors observed by continuous RX |
| `raw_radio` | Underlying `SX126x` object |

Avoid mixing direct raw configuration changes with high-level setters: the wrapper caches some configuration values.

### `SX126x` native interface

```python
SX126x(spi, cs, reset, busy, dio1, baudrate=2_000_000, timeout=1.0)
```

```python
configure_lora(frequency=915, power=0, tcxo_voltage=1.8,
               dio2_rf_switch=True, spreading_factor=7,
               bandwidth=125, coding_rate=5, preamble_length=8,
               crc=True, sync_word=0x1424, ldro=None,
               invert_iq=False, tcxo_delay_ms=5, ramp_time_us=200)
```

| Method | Behaviour |
| --- | --- |
| `configure_lora(...)` | Resets and configures the radio for LoRa. |
| `send(payload, timeout=3, *, keep_listening=False)` | Sends raw bytes; returns TX IRQ flags, raises on TX failure. |
| `receive(timeout=10)` | Returns `(payload, rssi, snr)` or None; raises on detected header/CRC errors. |
| `listen()` / `poll_receive()` | Continuous RX / nonblocking packet retrieval. |
| `standby(mode=0)` / `idle()` | Enter standby; mode 0 = RC, 1 = XOSC. |
| `sleep()` / `wakeup()` | Warm sleep and explicit wakeup. |
| `set_frequency(frequency_mhz)` | Programs RF frequency; calibrate the image when changing bands. |
| `calibrate_image(frequency_mhz)` | Image calibration for supported bands. |
| `set_modulation_params(spreading_factor=7, bandwidth=125, coding_rate=5, ldro=None)` | Programs LoRa modulation (bandwidth in kHz). |
| `set_tx_params(power, ramp_time_us=200)` | Programs nominal TX power and ramp. |
| `set_packet_params(payload_length)` | Programs packet parameters using current preamble, CRC and IQ settings. |
| `set_tcxo(voltage, delay_ms=5)` / `set_rf_switch(enabled=True)` | Board-specific oscillator and RF switch configuration. |
| `get_status()` / `get_device_errors()` / `clear_device_errors()` | Chip status and device error management. |
| `get_irq()` / `clear_irq(mask=0x03FF)` | Read or clear IRQ flags. |
| `read_register(address, length=1)` / `write_register(address, data)` | Direct register access. |
| `update_register(address, mask, value)` | Masked register update. |
| `read_command(opcode, length)` / `write_command(opcode, data=b'')` | Low-level chip commands. |
| `read_buffer(offset, length)` / `write_buffer(data, offset=0)` | Radio packet buffer access. |
| `reset()` / `deinit()` | Hardware reset / release owned GPIO resources. |

Native configuration methods are intended for callers who manage radio state explicitly. Enter standby before changing radio parameters unless the method explicitly handles state transitions. The high-level property setters handle normal listening-state restoration.

### Power management and cleanup

```python
radio.sleep()
# Perform other application work.
radio.wakeup()
radio.listen()
```

Warm sleep preserves configured radio state, with explicit retention of registers needed for silicon workarounds. Radio operations can automatically wake the device. Radio sleep does not put the microcontroller or display to sleep.

When finished, release the radio and the caller-owned SPI bus:

```python
try:
    radio.idle()
finally:
    radio.deinit()
    spi.deinit()
```

Do not deinitialize a shared SPI bus while other peripherals still use it.

## Field tester

`examples/link_tester/code.py` is a standalone link tester developed for the Heltec Wireless Paper, with radio operation also verified on the Vision Master E290. The dashboard layout was designed for the Wireless Paper display; E290-specific display layout is not yet qualified. It uses the native driver and built-in e-paper display.

- One board initiates periodic PING packets; the other responds with PONG packets containing measured RSSI and SNR.
- The portable board displays local and remote signal quality, round-trip latency, packet loss and link state.
- Short button press cycles nominal TX power through 0, 5 and 10 dBm.
- Hold the button for at least one second and release to reset session statistics.
- Display updates are rate-limited to respect e-paper refresh constraints.

Edit the `ROLES` mapping in the example to match your board UIDs (`microcontroller.cpu.uid.hex()`). Set the portable unit to `INITIATOR` and the stationary unit to `RESPONDER`. Install the current driver and example on both boards. The repository includes `examples/link_tester/deploy.sh` for the original development setup; review its port and deployment assumptions before use.

Statistics are held in RAM, not persisted across reboot. Battery voltage measurement is not implemented. The two boards should remain on matching modulation settings; transmit power can be adjusted independently.

## Troubleshooting

| Symptom | Check |
| --- | --- |
| ImportError | Verify `lib/sx126x.py` exists and is the intended revision. |
| BUSY timeout | Check power, reset, BUSY wiring, SPI pins and oscillator configuration. |
| XOSC startup error | Check TCXO voltage and startup delay against board documentation. A transient warm-wakeup error has been observed and handled on the tested boards; persistent errors need investigation. |
| TX succeeds but no RX | Check frequency, SF, bandwidth, coding rate, sync word, IQ polarity, antenna and framing. |
| ACK timeout | Confirm distinct node addresses, destination, `with_ack=True` on receiver and sufficient ACK wait. |
| Low RSSI / short range | Check antenna suitability, placement, RF switch configuration and board-specific PA settings. |
| Display does not update | Check display busy state and refresh interval; e-paper updates are not instantaneous. |
| Serial test upload fails | A raw REPL transport timeout is not necessarily an RF failure; inspect both endpoint logs and rerun the affected probe. |

## Development and testing

The driver is in `sx126x.py`; applications are under `examples/`, hardware probes under `tests/`, and hardware audit notes under `docs/`.

Host setup:

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install pyserial
```

The development harness uses two physical boards, originally `/dev/ttyUSB0` and `/dev/ttyUSB2`. Check port assignments and UID mappings before running tests.

```sh
PROBE=radio_probe.py python -u tests/discovery.py /dev/ttyUSB0
./tests/pingpong_test.sh
./tests/continuous_pingpong_test.sh
./tests/modulation_test.sh
./tests/radiohead_test.sh
./tests/ack_test.sh
./tests/sleep_ack_test.sh
./tests/iq_link_test.sh
```

Inspect both endpoints' explicit pass markers, not only launcher exit codes. The serial harness may not propagate every probe failure as a nonzero exit status.

The v0.10 hardware regression demonstrated 20/20 blocking and 20/20 continuous round trips, all nine modulation profiles (including a successful SF9 retest), RadioHead framing, lost-ACK recovery, warm-sleep datagrams and matching/mismatched IQ polarity behaviour. All 32 nominal power settings and all eight ramp settings were checked on both Wireless Paper boards; ramp settings were also exercised over the air at low power.

Contributions are welcome. For bug reports, include board/module revision, CircuitPython version, driver revision, oscillator/RF switch configuration, relevant code and both endpoint logs where available. Keep hardware-specific assumptions explicit and avoid introducing MicroPython-only APIs. For changes to the radio protocol or register handling, include a reproducible hardware example or probe when practical.

Additional field validation on the Vision Master E290 demonstrated successful PING/PONG communication with the original Wireless Paper initiator at 915 MHz, SF7, BW125 and CR4/5. This was an application-level interoperability check, not a full regression on the E290.

## Limitations

- LoRa point-to-point only; no LoRaWAN MAC, join procedure, encryption or network server integration.
- SX1262-specific PA setup; other SX126x variants need qualification.
- Full hardware regression is limited to the Heltec Wireless Paper. Basic bidirectional communication is verified on the Vision Master E290; other boards remain unverified.
- Crystal-only operation, external RF switch variants and actual SX127x interoperability are unverified.
- Nominal TX power settings are not calibrated RF measurements; maximum-power operation, spectral compliance and ramp waveforms remain unmeasured.
- Continuous RX is polled, not a queued interrupt-driven receive service. Applications should poll promptly; packets can be missed while busy.
- Warm sleep has been exercised; whole-board power consumption and cold-sleep recovery are not characterized.
- The high-level API is RFM9x-inspired, not a guaranteed drop-in replacement for every RFM9x feature.

## References and licensing

- [CircuitPython documentation](https://docs.circuitpython.org/)
- [Semtech SX1262 product documentation](https://www.semtech.com/products/wireless-rf/lora-connect/sx1262)
- [Semtech SX126x reference driver](https://github.com/Lora-net/sx126x_driver)
- [Heltec ESP32 reference implementation](https://github.com/HelTecAutomation/Heltec_ESP32)
- [Adafruit CircuitPython RFM9x](https://github.com/adafruit/Adafruit_CircuitPython_RFM9x)
- [micropySX126X](https://github.com/ehong-tl/micropySX126X) — early reference investigated during development.

This project is distributed under the GNU General Public License, version 3 (see [LICENSE.md](LICENSE.md)). See that file for applicable licensing terms and preserve any required upstream copyright and attribution notices. Consult `docs/` for hardware audit details and reference revisions.
