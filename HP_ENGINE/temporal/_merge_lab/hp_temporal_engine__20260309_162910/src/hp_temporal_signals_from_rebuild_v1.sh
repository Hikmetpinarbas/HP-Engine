#!/data/data/com.termux/files/usr/bin/bash
set -euo pipefail

if [ $# -lt 1 ]; then
  echo "USAGE: hp_temporal_signals_from_rebuild_v1.sh <mid>"
  exit 1
fi

MID="$1"
python 04_CODE/hp_temporal_signal_factory_v1.py "$MID"
