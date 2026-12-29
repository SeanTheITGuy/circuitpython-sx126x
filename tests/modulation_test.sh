#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."
mkdir -p logs

export PROBE=pingpong_probe.py
export TEST_COUNT=5
export TEST_INTERVAL=0.5
export TEST_REPLY_TIMEOUT=8.0
export TEST_TX_TIMEOUT=8.0
export TEST_RX_TIMEOUT=30.0
export TEST_START_DELAY=1.0

PASSED=0
FAILED=0

run_profile() {
    local name="$1"

    export TEST_SF="$2"
    export TEST_BW="$3"
    export TEST_CR="$4"
    export TEST_PREAMBLE="${5:-8}"
    export TEST_CRC="${6:-True}"
    export TEST_SYNC_WORD="${7:-0x1424}"

    local rx_log="logs/${name}_rx.log"
    local tx_log="logs/${name}_tx.log"

    echo
    echo "========================================"
    echo "PROFILE: $name"
    echo "SF=$TEST_SF BW=$TEST_BW CR=4/$TEST_CR"
    echo "Preamble=$TEST_PREAMBLE CRC=$TEST_CRC"
    echo "Sync word=$TEST_SYNC_WORD"
    echo "========================================"

    python -u tests/discovery.py /dev/ttyUSB0 \
        > "$rx_log" 2>&1 &

    local rx_pid=$!

    sleep 5

    python -u tests/discovery.py /dev/ttyUSB2 \
        > "$tx_log" 2>&1 &

    local tx_pid=$!

    local status=0

    wait "$tx_pid" || status=1
    wait "$rx_pid" || status=1

    echo "===== INITIATOR ====="
    cat "$tx_log"

    echo "===== RESPONDER ====="
    cat "$rx_log"

    if [[ "$status" -eq 0 ]] &&
       grep -q '^PING/PONG PROBE PASSED' "$tx_log" &&
       grep -q '^RESPONDER PROBE PASSED' "$rx_log" &&
       grep -q '^Final errors: 0x0000' "$tx_log" &&
       grep -q '^Final errors: 0x0000' "$rx_log" &&
       grep -q "^SF: $TEST_SF$" "$tx_log" &&
       grep -q "^SF: $TEST_SF$" "$rx_log" &&
       ! grep -Eq 'FAILED:|^ERROR:' "$tx_log" "$rx_log"
    then
        echo "RESULT: $name PASSED"
        PASSED=$((PASSED + 1))
    else
        echo "RESULT: $name FAILED"
        FAILED=$((FAILED + 1))
    fi

    sleep 2
}

#           Name          SF  BW   CR  Preamble CRC   Sync
run_profile sf7_bw125      7  125  5
run_profile sf9_bw125      9  125  5
run_profile sf12_bw125    12  125  5
run_profile sf7_bw250      7  250  5
run_profile sf7_bw500 7 500 5
run_profile sf7_cr8        7  125  8
run_profile long_preamble  7  125  5   16
run_profile no_crc         7  125  5    8 False
run_profile public_sync    7  125  5    8 True  0x3444

echo
echo "========================================"
echo "MODULATION TEST SUMMARY"
echo "Passed: $PASSED"
echo "Failed: $FAILED"
echo "========================================"

[[ "$FAILED" -eq 0 ]]
