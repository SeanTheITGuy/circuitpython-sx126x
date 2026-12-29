#!/usr/bin/env bash
set -euo pipefail

mkdir -p logs

PROBE=radiohead_probe.py python -u tests/discovery.py \
    /dev/ttyUSB0 > logs/radiohead_rx.log 2>&1 &

RX_PID=$!

sleep 5

PROBE=radiohead_probe.py python -u tests/discovery.py \
    /dev/ttyUSB2 > logs/radiohead_tx.log 2>&1 &

TX_PID=$!

wait "$TX_PID"
wait "$RX_PID"

echo "===== TRANSMITTER ====="
cat logs/radiohead_tx.log

echo "===== RECEIVER ====="
cat logs/radiohead_rx.log
