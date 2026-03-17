#!/data/data/com.termux/files/usr/bin/bash
set -euo pipefail

if [ $# -lt 1 ]; then
  echo "USAGE: hp_structure_v1_from_rebuild.sh <mid>"
  exit 1
fi

MID="$1"
BASE="tmp/rebuild_${MID}"
SEQ="$BASE/possession_sequences.patched.json"
OUT="$BASE/structures.patched.json"

if [ ! -f "$SEQ" ]; then
  echo "INFO=missing sequence rebuild artifact, invoking semantic rebuild"
  tools/hp_event_type_patch_rebuild_v1.sh "$MID"
fi

if [ ! -f "$SEQ" ]; then
  echo "NO_SEQ=$SEQ"
  exit 1
fi

python 04_CODE/hp_structure_proxy_engine_v1.py \
  "$MID" \
  "$SEQ" \
  "$OUT"

echo "DONE_MID=$MID"
echo "OUT=$OUT"
