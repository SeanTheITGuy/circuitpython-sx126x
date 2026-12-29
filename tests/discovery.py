
#!/usr/bin/env python3

import serial
import time
import sys
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

PORTS = sys.argv[1:] or [
    "/dev/ttyUSB0",
    "/dev/ttyUSB2",
]

driver = (ROOT / "sx126x.py").read_text()
probe = (ROOT / "tests" / os.getenv("PROBE", "radio_probe.py")).read_text()

# Sanity check before touching the boards.
if "class SX126x:" not in driver:
    raise RuntimeError("sx126x.py does not contain the driver")

source = (driver + "\n\n" + probe + "\n").encode()


def read_until(ser, marker, timeout=10):
    result = bytearray()
    deadline = time.monotonic() + timeout

    while time.monotonic() < deadline:
        data = ser.read(1)

        if data:
            result.extend(data)

            if result.endswith(marker):
                return bytes(result)

    raise TimeoutError(
        f"Waiting for {marker!r}; received {bytes(result)!r}"
    )


def execute(port):
    with serial.Serial(port, 115200, timeout=0.1) as ser:
        time.sleep(0.3)

        # Interrupt running code.
        ser.write(b"\r\x03\x03")
        time.sleep(0.3)
        ser.reset_input_buffer()

        # Enter raw REPL.
        ser.write(b"\x01")
        read_until(ser, b">", timeout=5)

        try:
            # Send small, paced chunks to avoid UART overflow.
            for offset in range(0, len(source), 32):
                ser.write(source[offset:offset + 32])
                ser.flush()
                time.sleep(0.025)

            # Execute.
            ser.write(b"\x04")

            ack = read_until(ser, b"OK", timeout=5)

            stdout = read_until(ser, b"\x04", timeout=180)
            stderr = read_until(ser, b"\x04", timeout=5)

            print(stdout[:-1].decode(errors="replace"))

            if stderr[:-1]:
                print("ERROR:")
                print(stderr[:-1].decode(errors="replace"))

            read_until(ser, b">", timeout=5)

        finally:
            # Return to friendly REPL.
            ser.write(b"\x02")


print(f"Driver: {len(driver)} bytes")
print(f"Probe:  {len(probe)} bytes")
print(f"Total:  {len(source)} bytes")

for port in PORTS:
    print("\n" + "=" * 60)
    print(port)
    print("=" * 60)

    try:
        execute(port)
    except Exception as exc:
        print(f"FAILED: {exc}")

