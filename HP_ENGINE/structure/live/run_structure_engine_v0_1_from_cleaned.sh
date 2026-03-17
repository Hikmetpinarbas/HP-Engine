#!/data/data/com.termux/files/usr/bin/bash
set -euo pipefail

MID="${1:-GS_ALA_20260228}"
TS="${2:-$(date +%Y%m%d_%H%M%S)}"

CANON="$HOME/hpfa/input/L0/$MID/processed/fused_canonical/fused_canonical_events_v0_2_2_constitutional.jsonl"
SEQ="$(ls -1t "$HOME"/storage/downloads/HPFA_SEQUENCE_V1_4_4_MICRO_CLEANUP_${MID}_*_sequences.jsonl 2>/dev/null | head -n 1)"

"$HOME/hpfa/HP_ENGINE/structure/live/run_structure_engine_v0_1.sh" "$MID" "$TS" "$CANON" "$SEQ"
