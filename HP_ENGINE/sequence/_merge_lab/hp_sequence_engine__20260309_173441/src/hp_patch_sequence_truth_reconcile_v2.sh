#!/data/data/com.termux/files/usr/bin/bash
set -euo pipefail

FILE="$HOME/hpfa/tools/hp_sequence_truth_reconcile_v1.py"
[ -f "$FILE" ] || { echo "BLOCK: missing file -> $FILE" 1>&2; exit 2; }

cp -f "$FILE" "$FILE.bak.$(date +%Y%m%d_%H%M%S)"

python - "$FILE" <<'PY'
from pathlib import Path
import sys

path = Path(sys.argv[1])
src = path.read_text(encoding="utf-8")

src = src.replace(
'''seq_passes = num(metrics.get("passes_total"))
seq_shots = num(metrics.get("shots_total"))
seq_events = num(metrics.get("events_total"))
seq_sequences = num(metrics.get("sequences_total"))''',
'''seq_passes = num(metrics.get("passes_total"))
seq_shots = num(metrics.get("shots_total"))

seq_events = metrics.get("events_total", None)
seq_sequences = metrics.get("sequences_total", None)'''
)

src = src.replace(
'''    "sequence_context": {
        "events_total": seq_events,
        "sequences_total": seq_sequences,
        "passes_total": seq_passes,
        "shots_total": seq_shots
    },''',
'''    "sequence_context": {
        "events_total": seq_events,
        "sequences_total": seq_sequences,
        "passes_total": seq_passes,
        "shots_total": seq_shots
    },'''
)

path.write_text(src, encoding="utf-8")
print(f"OK: patched={path}")
print("OK: patch_sequence_truth_reconcile_v2_pass")
PY
