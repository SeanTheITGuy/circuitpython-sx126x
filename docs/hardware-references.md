# Hardware references

## Semtech SX126x reference driver

Repository:
https://github.com/Lora-net/sx126x_driver

Reference commit:
a10c5dfdf89788c6ac805e9fe98889de44175aa2

Relevant source files:
- src/sx126x.c
- src/sx126x.h
- src/sx126x_regs.h

## Silicon errata under review

- TX modulation quality at 500 kHz LoRa bandwidth
- PA clamp resistance to antenna mismatch
- IQ polarity optimization
- RTC timeout handling

## Hardware validation platform

- Two Heltec Wireless Paper boards
- SX1262 LoRa transceiver
- ESP32-S3
- CircuitPython 11.0.1
- 915 MHz
- 0 dBm bench testing
