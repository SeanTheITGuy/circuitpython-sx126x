#!/usr/bin/env bash
set -euo pipefail

mkdir -p logs

PROBE=continuous_probe.py python -u tests/discovery.py \
    /dev/ttyUSB0 > logs/continuous_rx.log 2>&1 &

RX_PID=$!

sleep 5

PROBE=continuous_probe.py python -u tests/discovery.py \
    /dev/ttyUSB2 > logs/continuous_tx.log 2>&1 &

TX_PID=$!

wait "$TX_PID"
wait "$RX_PID"

echo "===== TRANSMITTER ====="
cat logs/continuous_tx.log

echo "===== RECEIVER ====="
cat logs/continuous_rx.log
