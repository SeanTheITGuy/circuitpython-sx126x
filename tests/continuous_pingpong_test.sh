#!/usr/bin/env bash
set -euo pipefail

mkdir -p logs

PROBE=continuous_pingpong_probe.py python -u tests/discovery.py \
    /dev/ttyUSB0 > logs/continuous_pong.log 2>&1 &

RX_PID=$!

sleep 5

PROBE=continuous_pingpong_probe.py python -u tests/discovery.py \
    /dev/ttyUSB2 > logs/continuous_ping.log 2>&1 &

TX_PID=$!

wait "$TX_PID"
wait "$RX_PID"

echo "===== INITIATOR ====="
cat logs/continuous_ping.log

echo "===== RESPONDER ====="
cat logs/continuous_pong.log
