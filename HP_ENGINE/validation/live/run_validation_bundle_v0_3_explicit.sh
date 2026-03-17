#!/data/data/com.termux/files/usr/bin/bash
set -euo pipefail

OBSERVATIONS=""
MECHANISMS=""
DIAGNOSES=""
CLAIMS=""
INTELLIGENCE=""
OUTPUT_DIR=""
RULES="$HOME/hpfa/HP_ENGINE/validation/registry/validation_rules_v0_3.json"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --observations) OBSERVATIONS="$2"; shift 2 ;;
    --mechanisms) MECHANISMS="$2"; shift 2 ;;
    --diagnoses) DIAGNOSES="$2"; shift 2 ;;
    --claims) CLAIMS="$2"; shift 2 ;;
    --intelligence) INTELLIGENCE="$2"; shift 2 ;;
    --output-dir) OUTPUT_DIR="$2"; shift 2 ;;
    --rules) RULES="$2"; shift 2 ;;
    *) echo "Bilinmeyen argüman: $1" >&2; exit 1 ;;
  esac
done

[[ -n "$OBSERVATIONS" && -n "$MECHANISMS" && -n "$DIAGNOSES" && -n "$CLAIMS" && -n "$INTELLIGENCE" && -n "$OUTPUT_DIR" ]] || {
  echo "HATA: zorunlu argüman eksik." >&2
  exit 1
}

for req in "$OBSERVATIONS" "$MECHANISMS" "$DIAGNOSES" "$CLAIMS" "$INTELLIGENCE" "$RULES"; do
  [[ -f "$req" ]] || { echo "HATA: dosya bulunamadı: $req" >&2; exit 1; }
done

mkdir -p "$OUTPUT_DIR"

python3 "$HOME/hpfa/HP_ENGINE/validation/live/validation_core_v0_3.py" \
  "$OBSERVATIONS" \
  "$MECHANISMS" \
  "$DIAGNOSES" \
  "$CLAIMS" \
  "$INTELLIGENCE" \
  "$RULES" \
  "$OUTPUT_DIR"

cp -f "$OUTPUT_DIR/validation_v0_3_result.json" "$HOME/storage/downloads/" 2>/dev/null || true
cp -f "$OUTPUT_DIR/validation_v0_3_result.txt" "$HOME/storage/downloads/" 2>/dev/null || true
