# Heltec Wireless Paper hardware configuration audit

## Reference implementations

Heltec ESP32:
https://github.com/HelTecAutomation/Heltec_ESP32

Revision:
6ab5cf916e01b0930eaa2245323c728f849705c4

Semtech SX126x driver:
https://github.com/Lora-net/sx126x_driver

Revision:
a10c5dfdf89788c6ac805e9fe98889de44175aa2

## Test hardware

- Two Heltec Wireless Paper ESP32-S3 boards
- SX1262 radio
- CircuitPython 11.0.1
- 915 MHz configuration
- Test date: 2026-12-29

## TCXO configuration

Heltec firmware specifies:

- DIO3-controlled TCXO
- 1.8 V supply
- 5 ms startup delay
- Calibration mask 0x7F
- DIO2 automatic RF switching

Tested combinations:

| Voltage | Delay | XOSC startups | Warm wakeups |
|---------|-------|---------------|--------------|
| 1.6 V   | 10 ms | 10/10         | 10/10        |
| 1.6 V   | 5 ms  | 10/10         | 10/10        |
| 1.8 V   | 10 ms | 10/10         | 10/10        |
| 1.8 V   | 5 ms  | 10/10         | 10/10        |

All warm wakeups produced the transient XOSC_START_ERR
condition. The existing recovery procedure cleared the
condition successfully in all 40 cases.

No persistent device errors were observed.

The tests do not establish the root cause of the
transient oscillator error.

## Overcurrent protection

Register: 0x08E7

Semtech documents OCP values in increments of 2.5 mA.

Observed on both boards:

- After reset: 0x18 (60 mA)
- After SX1262 SetPaConfig: 0x38 (140 mA)
- After LoRa configuration: 0x38 (140 mA)
- After warm sleep: 0x38 (140 mA)

All ten warm sleep retention tests passed.

Explicit OCP configuration is unnecessary for the
tested PA configuration.

Heltec source comments identifying these values as
80 mA and 160 mA are inconsistent with Semtech's
documentation.

## Outstanding verification

- Physical schematic confirmation of TCXO supply
- Crystal-based module support
- PA operating points and output power mapping
- RF ramp time selection
- Actual RF output power and spectral measurements
- Temperature and supply-voltage tolerance testing
