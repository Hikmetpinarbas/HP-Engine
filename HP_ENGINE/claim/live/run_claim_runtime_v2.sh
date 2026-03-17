#!/data/data/com.termux/files/usr/bin/bash
set -euo pipefail

SEQUENCES=""
PATTERNS=""
METRICS_BASE=""
METRICS_TEAM=""
METRICS_CONTEXT=""
OUTPUT_DIR=""
MATCH_ID=""
TEAM_ID=""

while [[ $# -gt 0 ]]; do
  case "$1" in
    --sequences) SEQUENCES="$2"; shift 2 ;;
    --patterns) PATTERNS="$2"; shift 2 ;;
    --metrics-base) METRICS_BASE="$2"; shift 2 ;;
    --metrics-team) METRICS_TEAM="$2"; shift 2 ;;
    --metrics-context) METRICS_CONTEXT="$2"; shift 2 ;;
    --output-dir) OUTPUT_DIR="$2"; shift 2 ;;
    --match-id) MATCH_ID="$2"; shift 2 ;;
    --team-id) TEAM_ID="$2"; shift 2 ;;
    *) echo "Bilinmeyen argüman: $1" >&2; exit 1 ;;
  esac
done

[[ -n "$SEQUENCES" && -n "$PATTERNS" && -n "$METRICS_BASE" && -n "$METRICS_TEAM" && -n "$METRICS_CONTEXT" && -n "$OUTPUT_DIR" ]] || {
  echo "HATA: zorunlu argüman eksik." >&2
  exit 1
}

for req in "$SEQUENCES" "$PATTERNS" "$METRICS_BASE" "$METRICS_TEAM" "$METRICS_CONTEXT"; do
  [[ -f "$req" ]] || { echo "HATA: dosya bulunamadı: $req" >&2; exit 1; }
done

mkdir -p "$OUTPUT_DIR"

cd ~/hpfa

python3 HP_ENGINE/claim/live/claim_runtime_v2.py \
  --sequences "$SEQUENCES" \
  --patterns "$PATTERNS" \
  --metrics-base "$METRICS_BASE" \
  --metrics-team "$METRICS_TEAM" \
  --metrics-context "$METRICS_CONTEXT" \
  --output-dir "$OUTPUT_DIR" \
  --match-id "${MATCH_ID:-}" \
  --team-id "${TEAM_ID:-}"

if [[ -d "$HOME/storage/downloads" ]]; then
  cp -f "$OUTPUT_DIR/observations_v2.jsonl" "$HOME/storage/downloads/" 2>/dev/null || true
  cp -f "$OUTPUT_DIR/mechanisms_v2.jsonl" "$HOME/storage/downloads/" 2>/dev/null || true
  cp -f "$OUTPUT_DIR/diagnoses_v2.jsonl" "$HOME/storage/downloads/" 2>/dev/null || true
  cp -f "$OUTPUT_DIR/claims_v2_consolidated.jsonl" "$HOME/storage/downloads/" 2>/dev/null || true
  cp -f "$OUTPUT_DIR/claims_v2_summary.json" "$HOME/storage/downloads/" 2>/dev/null || true
  cp -f "$OUTPUT_DIR/claims_v2_report_surface.json" "$HOME/storage/downloads/" 2>/dev/null || true
fi
