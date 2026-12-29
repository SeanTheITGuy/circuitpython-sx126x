#!/usr/bin/env bash
set -euo pipefail

mkdir -p logs

PROBE=ramp_link_probe.py python -u tests/discovery.py \
    /dev/ttyUSB0 > logs/pong.log 2>&1 &

RX_PID=$!

sleep 5

PROBE=ramp_link_probe.py python -u tests/discovery.py \
    /dev/ttyUSB2 > logs/ping.log 2>&1 &

TX_PID=$!

wait "$TX_PID"
wait "$RX_PID"

echo "===== INITIATOR ====="
cat logs/ping.log

echo "===== RESPONDER ====="
cat logs/pong.log
