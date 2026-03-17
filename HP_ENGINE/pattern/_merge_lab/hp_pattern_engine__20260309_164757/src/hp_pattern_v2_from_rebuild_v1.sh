#!/data/data/com.termux/files/usr/bin/bash
set -euo pipefail

if [ $# -lt 1 ]; then
  echo "USAGE: hp_pattern_v2_from_rebuild_v1.sh <mid>"
  exit 1
fi

MID="$1"
BASE="tmp/rebuild_${MID}"
SEQ="$BASE/possession_sequences.patched.json"
GRF="09_OUTPUT/${MID}/tactical_graph.json"
OUT="$BASE/patterns.v2.json"

if [ ! -f "$SEQ" ]; then
  echo "INFO=missing sequence rebuild artifact, invoking semantic rebuild"
  tools/hp_event_type_patch_rebuild_v1.sh "$MID"
fi

if [ ! -f "$SEQ" ]; then
  echo "NO_SEQ=$SEQ"
  exit 1
fi

if [ ! -f "$GRF" ]; then
  echo "NO_GRAPH=$GRF"
  exit 1
fi

python 04_CODE/hp_pattern_engine_v2.py \
  "$MID" \
  "$SEQ" \
  "$GRF" \
  "$OUT"

echo "DONE_MID=$MID"
echo "OUT=$OUT"
