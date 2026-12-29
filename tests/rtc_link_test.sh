#!/usr/bin/env bash
set -euo pipefail

mkdir -p logs

PROBE=rtc_link_probe.py python -u tests/discovery.py \
    /dev/ttyUSB0 > logs/rtc_responder.log 2>&1 &

RX_PID=$!

sleep 5

PROBE=rtc_link_probe.py python -u tests/discovery.py \
    /dev/ttyUSB2 > logs/rtc_initiator.log 2>&1 &

TX_PID=$!

wait "$TX_PID"
wait "$RX_PID"

echo "===== INITIATOR ====="
cat logs/rtc_initiator.log

echo "===== RESPONDER ====="
cat logs/rtc_responder.log
