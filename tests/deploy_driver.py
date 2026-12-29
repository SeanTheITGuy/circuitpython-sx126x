import serial
import time
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PORTS = sys.argv[1:] or ["/dev/ttyUSB0", "/dev/ttyUSB2"]
DRIVER = (ROOT / "sx126x.py").read_bytes()


def read_until(ser, marker, timeout=10):
    result = ser.read_until(marker)
    if not result.endswith(marker):
        raise RuntimeError(
            "Expected %r, received %r" % (marker, result)
        )
    return result


def command(ser, source):
    ser.write(source.encode() + b"\x04")
    ser.flush()

    read_until(ser, b"OK")
    stdout = read_until(ser, b"\x04")[:-1]
    stderr = read_until(ser, b"\x04")[:-1]
    read_until(ser, b">")

    if stderr:
        raise RuntimeError(stderr.decode(errors="replace"))

    return stdout.decode(errors="replace")


def deploy(port):
    print("\nDeploying to", port)

    with serial.Serial(port, 115200, timeout=10) as ser:
        time.sleep(0.3)
        ser.write(b"\r\x03")
        time.sleep(1)
        ser.write(b"\x03")
        time.sleep(0.5)
        ser.reset_input_buffer()

        ser.write(b"\x02\r")
        read_until(ser, b">>> ")
        ser.reset_input_buffer()

        ser.write(b"\x01")
        read_until(ser, b"raw REPL; CTRL-B to exit")
        read_until(ser, b">")

        try:
            print(command(ser, '''
import os

if "code.py" in os.listdir("/"):
    if "link_tester.py" in os.listdir("/"):
        raise RuntimeError("link_tester.py already exists")
    os.rename("/code.py", "/link_tester.py")

if "lib" not in os.listdir("/"):
    os.mkdir("/lib")

print("Filesystem ready")
'''))

            command(
                ser,
                'f = open("/lib/sx126x.tmp", "wb")'
            )

            try:
                for offset in range(0, len(DRIVER), 256):
                    chunk = DRIVER[offset:offset + 256]

                    command(
                        ser,
                        "f.write(bytes.fromhex(%r))"
                        % chunk.hex()
                    )

                    print(
                        "\rUploaded %d/%d bytes"
                        % (
                            min(offset + 256, len(DRIVER)),
                            len(DRIVER),
                        ),
                        end="",
                        flush=True,
                    )
            finally:
                command(ser, "f.close()")

            print()

            # Read back the uploaded file and verify every byte.
            command(ser, """
import binascii
f = open("/lib/sx126x.tmp", "rb")
""")

            try:
                for offset in range(0, len(DRIVER), 256):
                    expected = DRIVER[offset:offset + 256]

                    actual = bytes.fromhex(
                        command(
                            ser,
                            "print(binascii.hexlify(f.read(256)).decode())"
                        ).strip()
                    )

                    if actual != expected:
                        raise RuntimeError(
                            "Verification failed at offset %d" % offset
                        )

                    print(
                        "\rVerified %d/%d bytes"
                        % (
                            offset + len(expected),
                            len(DRIVER),
                        ),
                        end="",
                        flush=True,
                    )

                if command(ser, "print(len(f.read(1)))").strip() != "0":
                    raise RuntimeError("Unexpected trailing data")

            finally:
                command(ser, "f.close()")

            print()
            print("Byte-for-byte verification: PASS")

            command(ser, '''
if "sx126x.py" in os.listdir("/lib"):
    os.remove("/lib/sx126x.py")

os.rename("/lib/sx126x.tmp", "/lib/sx126x.py")
''')

            print("Driver installed successfully")

        finally:
            ser.write(b"\x02")


for port in PORTS:
    deploy(port)
