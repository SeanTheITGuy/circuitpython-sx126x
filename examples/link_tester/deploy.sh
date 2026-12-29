#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/../.."

upload() {
    local port="$1"
    local source="$2"
    local destination="$3"

    # Work around mpremote/CircuitPython file creation issue.
    mpremote connect "$port" exec \
        "open('$destination', 'ab').close()"

    mpremote connect "$port" fs cp \
        "$source" ":$destination"
}

for port in "${@:-/dev/ttyUSB0 /dev/ttyUSB2}"; do
    for device in $port; do
        echo "===== Deploying to $device ====="

        upload "$device" sx126x.py /sx126x.py
        upload "$device" examples/link_tester/code.py /code.py

        mpremote connect "$device" exec "import os; print(os.listdir('/'))"
        mpremote connect "$device" reset
    done
done
