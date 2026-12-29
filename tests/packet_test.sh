#!/usr/bin/env bash
set -euo pipefail

mkdir -p logs

PROBE=packet_probe.py python -u tests/discovery.py \
    /dev/ttyUSB0 > logs/rx.log 2>&1 &

RX_PID=$!

sleep 5

PROBE=packet_probe.py python -u tests/discovery.py \
    /dev/ttyUSB2 > logs/tx.log 2>&1 &

TX_PID=$!

wait "$TX_PID"
wait "$RX_PID"

echo "===== TRANSMITTER ====="
cat logs/tx.log

echo "===== RECEIVER ====="
cat logs/rx.log
