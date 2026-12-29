#!/usr/bin/env bash
set -euo pipefail

mkdir -p logs

PROBE=sleep_ack_probe.py python -u tests/discovery.py \
    /dev/ttyUSB0 > logs/sleep_ack_rx.log 2>&1 &

RX_PID=$!

sleep 5

PROBE=sleep_ack_probe.py python -u tests/discovery.py \
    /dev/ttyUSB2 > logs/sleep_ack_tx.log 2>&1 &

TX_PID=$!

wait "$TX_PID"
wait "$RX_PID"

echo "===== TRANSMITTER ====="
cat logs/sleep_ack_tx.log

echo "===== RECEIVER ====="
cat logs/sleep_ack_rx.log
