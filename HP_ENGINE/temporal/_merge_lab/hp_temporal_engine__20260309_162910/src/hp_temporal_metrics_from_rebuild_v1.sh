#!/data/data/com.termux/files/usr/bin/bash
set -euo pipefail

if [ $# -lt 1 ]; then
  echo "USAGE: hp_temporal_metrics_from_rebuild_v1.sh <mid>"
  exit 1
fi

MID="$1"
BASE="tmp/rebuild_${MID}"
SIG="$BASE/temporal_signals.v1.json"
OUT="$BASE/temporal_metrics.v1.json"

if [ ! -f "$SIG" ]; then
  echo "NO_TEMPORAL_SIGNALS=$SIG"
  exit 1
fi

python 04_CODE/hp_temporal_metric_engine_v1.py \
  "$MID" \
  "$SIG" \
  "$OUT"

echo "DONE_MID=$MID"
echo "OUT=$OUT"
