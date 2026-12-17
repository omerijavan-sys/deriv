#!/usr/bin/env bash
# Run on a machine with normal internet (Deriv's API is WebSocket-only).
set -euo pipefail
cd "$(dirname "$0")"
pip install -q websockets numpy
python3 fetch_candles.py R_75 365
python3 fetch_candles.py frxXAUUSD 365 || echo "Gold fetch failed - see output above"
python3 test_mechanics.py
echo; echo "=== A) \$10 balance, 25% of balance per trade (uncapped) ==="
python3 v4c_backtest.py data/*_1h.csv
echo; echo "=== B) \$10 balance, 25% capped at \$1, skip below \$0.35 (tiny-account rule) ==="
python3 v4c_backtest.py data/*_1h.csv --stake-cap 1.0 --stake-min 0.35
