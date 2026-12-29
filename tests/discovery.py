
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

import ast

test_config = ""

for key, value in sorted(os.environ.items()):
    if key.startswith("TEST_"):
        parsed = ast.literal_eval(value)
        test_config += f"{key} = {parsed!r}\n"

source = (
    driver + "\n\n" +
    test_config + "\n" +
    probe + "\n"
).encode()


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

        # Interrupt running code and allow cleanup.
        ser.write(b"\r\x03")
        ser.flush()
        time.sleep(1.0)

        ser.write(b"\x03")
        ser.flush()
        time.sleep(0.5)

        # Establish friendly REPL first.
        ser.reset_input_buffer()
        ser.write(b"\x02\r")
        read_until(ser, b">>> ", timeout=10)

        # Explicitly verify raw REPL entry.
        ser.reset_input_buffer()
        ser.write(b"\x01")
        ser.flush()

        read_until(
            ser,
            b"raw REPL; CTRL-B to exit",
            timeout=10,
        )

        read_until(ser, b">", timeout=5)

        print("Raw REPL established", flush=True)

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

            print(stdout[:-1].decode(errors="replace").replace("\r\n", "\n"))

            if stderr[:-1]:
                print("ERROR:")
                print(stderr[:-1].decode(errors="replace").replace("\r\n", "\n"))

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

