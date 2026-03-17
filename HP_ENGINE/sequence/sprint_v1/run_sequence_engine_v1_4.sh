#!/data/data/com.termux/files/usr/bin/bash
set -u

ROOT="$HOME/hpfa"
MATCH_ID="${1:-GS_ALA_20260228}"
TS="${2:-$(date +%Y%m%d_%H%M%S)}"

ENGINE="$ROOT/HP_ENGINE/sequence/sprint_v1/sequence_engine_v1_4.py"
FUSED="$ROOT/input/L0/$MATCH_ID/processed/fused_canonical/fused_canonical_events_v0_1.jsonl"
OUTDIR="$ROOT/_diag"

if [ ! -f "$ENGINE" ]; then
  echo "MISSING ENGINE: $ENGINE"
  exit 1
fi

if [ ! -f "$FUSED" ]; then
  echo "MISSING FUSED: $FUSED"
  exit 1
fi

python3 "$ENGINE" "$FUSED" "$MATCH_ID" "$TS" "$OUTDIR"

mkdir -p "$HOME/storage/downloads"
cp -f "$OUTDIR/sequence_v1_4_${MATCH_ID}_${TS}_summary.json" "$HOME/storage/downloads/HPFA_SEQUENCE_V1_4_${MATCH_ID}_${TS}_summary.json"
cp -f "$OUTDIR/sequence_v1_4_${MATCH_ID}_${TS}_trace.txt" "$HOME/storage/downloads/HPFA_SEQUENCE_V1_4_${MATCH_ID}_${TS}_trace.txt"
cp -f "$OUTDIR/sequence_v1_4_${MATCH_ID}_${TS}_run.log" "$HOME/storage/downloads/HPFA_SEQUENCE_V1_4_${MATCH_ID}_${TS}_run.log"
cp -f "$OUTDIR/sequence_v1_4_${MATCH_ID}_${TS}_possessions.json" "$HOME/storage/downloads/HPFA_SEQUENCE_V1_4_${MATCH_ID}_${TS}_possessions.json"
