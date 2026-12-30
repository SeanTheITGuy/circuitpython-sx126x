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

## v0.10 Hardware Configuration Results

Validated on two Heltec Wireless Paper boards running
CircuitPython 11.0.1.

### Oscillator configuration

- Default TCXO voltage: 1.8 V.
- Default TCXO startup delay: 5 ms.
- Configurable voltage and startup delay.
- Invalid settings rejected before hardware reconfiguration.
- Automatic warm sleep recovery verified.

### Power amplifier configuration

- Standard SX1262 PA configuration: 04 07 00 01.
- Automatic OCP configuration: 140 mA.
- PA clamp workaround retained across warm sleep.
- Supported nominal TX power range: -9 through +22 dBm.
- All 32 integer power settings verified on both boards.
- Default TX power remains 0 dBm.

### PA ramp timing

- All eight hardware ramp settings supported.
- Default ramp time remains 200 us.
- Heltec's 3400 us setting is supported.
- All eight settings verified through bidirectional packet tests.
- Runtime power and ramp changes preserve continuous RX state.

### Relative RF performance

Changing from the optimized +14 dBm PA configuration to
the standard SX1262 configuration improved measured RSSI
by approximately 4.8 dB at the same nominal TX power.

### Regression

- Blocking and continuous RX communication passed.
- All nine modulation profiles passed, including SF9 retest.
- RadioHead framing and address filtering passed.
- Reliable datagrams, retries and duplicate suppression passed.
- Reliable datagrams following warm sleep passed.
- IQ polarity positive and negative tests passed.

The initial SF9 regression completed all five RF round trips
but encountered a host-side raw REPL acknowledgement timeout.
The profile was subsequently retested.

### Remaining validation limitations

- Absolute RF output power has not been calibrated.
- Maximum-power RF transmissions have not been tested.
- Spectral compliance and PA ramp waveforms are unmeasured.
- Crystal-only operation remains unverified.
- Other SX126x boards require independent validation.
- Actual SX127x interoperability remains unverified.
