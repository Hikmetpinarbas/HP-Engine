#!/data/data/com.termux/files/usr/bin/bash
set -euo pipefail

[ -f "$HOME/hpfa/tools/hp_paths_env_v1.sh" ] && source "$HOME/hpfa/tools/hp_paths_env_v1.sh"

MATCH_ID="${1:-}"
SRC_CSV="${2:-}"

[ -n "$MATCH_ID" ] || { echo "BLOCK: usage: hp_run_sequence_v1.sh <MATCH_ID> <CANONICAL_CSV>" 1>&2; exit 2; }
[ -n "$SRC_CSV" ] || { echo "BLOCK: missing canonical csv" 1>&2; exit 2; }

bash "$HOME/hpfa/tools/sequence/hp_sequence_segmenter_v1.sh" "$MATCH_ID" "$SRC_CSV"

OUT_DIR="$HP_L2/$MATCH_ID"
echo "OK: preview_sequences"
sed -n '1,40p' "$OUT_DIR/sequences.csv"
echo "OK: preview_report"
sed -n '1,80p' "$OUT_DIR/sequence_report.json"
echo "OK: hp_run_sequence_v1_pass"
