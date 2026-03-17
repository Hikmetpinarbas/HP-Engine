#!/data/data/com.termux/files/usr/bin/bash
set -euo pipefail

CLAIMS=""
OUTPUT_DIR=""

while [[ $# -gt 0 ]]; do
  case "$1" in
    --claims) CLAIMS="$2"; shift 2 ;;
    --output-dir) OUTPUT_DIR="$2"; shift 2 ;;
    *) echo "Bilinmeyen argüman: $1" >&2; exit 1 ;;
  esac
done

[[ -n "$CLAIMS" && -n "$OUTPUT_DIR" ]] || {
  echo "HATA: --claims ve --output-dir zorunlu." >&2
  exit 1
}

[[ -f "$CLAIMS" ]] || {
  echo "HATA: claims dosyası bulunamadı: $CLAIMS" >&2
  exit 1
}

mkdir -p "$OUTPUT_DIR"

python3 ~/hpfa/HP_ENGINE/intelligence/live/intelligence_surface_v0_2.py \
  "$CLAIMS" \
  "$OUTPUT_DIR"

cp -f "$OUTPUT_DIR/intelligence_surface_v0_2.json" "$HOME/storage/downloads/" 2>/dev/null || true
cp -f "$OUTPUT_DIR/intelligence_surface_v0_2.txt" "$HOME/storage/downloads/" 2>/dev/null || true
