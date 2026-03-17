#!/data/data/com.termux/files/usr/bin/env python3
import os
import sys
import json
from pathlib import Path

if len(sys.argv) < 2:
    print("BLOCK: usage: hp_sequence_truth_reconcile_v1.py <EVENT_MID>", file=sys.stderr)
    raise SystemExit(2)

MID = sys.argv[1].strip()
HOME = Path.home()

HP_OUTPUT = Path((os.environ.get("HP_OUTPUT") or (HOME / "hpfa" / "09_OUTPUT")).strip())
OUT_DIR = HP_OUTPUT / MID
OUT_DIR.mkdir(parents=True, exist_ok=True)

metrics_path = OUT_DIR / "metrics.json"
sem_candidates = [
    OUT_DIR / "semantic_metrics.v2.cleaned.json",
    OUT_DIR / "semantic_metrics.cleaned.json",
    OUT_DIR / "semantic_metrics.v2.json",
    OUT_DIR / "semantic_metrics.json",
]

sem_path = None
for p in sem_candidates:
    if p.is_file():
        sem_path = p
        break

if not metrics_path.is_file():
    print(f"BLOCK: missing metrics.json -> {metrics_path}", file=sys.stderr)
    raise SystemExit(2)

if not sem_path:
    print("BLOCK: semantic metrics json not found", file=sys.stderr)
    raise SystemExit(2)

def load_json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception as e:
        print(f"BLOCK: failed to read json -> {path} :: {e}", file=sys.stderr)
        raise SystemExit(2)

def num(v):
    try:
        return float(v)
    except Exception:
        return 0.0

def diff_ratio(a, b):
    hi = max(abs(a), abs(b), 1.0)
    return round(abs(a - b) / hi, 4)

def status_from_pair(seq_v, sem_v):
    # fail-closed mantık: semantic var, sequence 0 ise kritik
    if sem_v > 0 and seq_v == 0:
        return "critical"
    r = diff_ratio(seq_v, sem_v)
    if r <= 0.10:
        return "ok"
    if r <= 0.35:
        return "warn"
    return "critical"

metrics = load_json(metrics_path)
sem = load_json(sem_path)

seq_passes = num(metrics.get("passes_total"))
seq_shots = num(metrics.get("shots_total"))

seq_events = metrics.get("events_total", None)
seq_sequences = metrics.get("sequences_total", None)

sem_passes = num(sem.get("passes_total_sem"))
sem_shots = num(sem.get("shots_total_sem"))
sem_turnovers = num(sem.get("turnovers_sem"))
sem_recoveries = num(sem.get("recoveries_sem"))
sem_progressive = num(sem.get("progressive_passes_sem"))

checks = []

checks.append({
    "metric": "passes_total",
    "sequence_value": seq_passes,
    "semantic_value": sem_passes,
    "abs_diff": round(abs(seq_passes - sem_passes), 2),
    "diff_ratio": diff_ratio(seq_passes, sem_passes),
    "status": status_from_pair(seq_passes, sem_passes),
    "reason": "semantic layer pas görüyor ama sequence-first katman pas sayamıyorsa üst metrik omurgası eksiktir"
})

checks.append({
    "metric": "shots_total",
    "sequence_value": seq_shots,
    "semantic_value": sem_shots,
    "abs_diff": round(abs(seq_shots - sem_shots), 2),
    "diff_ratio": diff_ratio(seq_shots, sem_shots),
    "status": status_from_pair(seq_shots, sem_shots),
    "reason": "semantic layer şut görüyor ama sequence-first katman şut sayamıyorsa aksiyon sınıflaması eksiktir"
})

overall = "ok"
if any(c["status"] == "critical" for c in checks):
    overall = "critical"
elif any(c["status"] == "warn" for c in checks):
    overall = "warn"

summary_lines = []
if overall == "ok":
    summary_lines.append("Sequence-first ve semantic truth arasında kritik çelişki yok.")
elif overall == "warn":
    summary_lines.append("Sequence-first ve semantic truth arasında orta düzey fark var; yorum dikkatli okunmalı.")
else:
    summary_lines.append("Sequence-first ve semantic truth arasında kritik uyumsuzluk var; üst rapor omurgası tam güvenilir değil.")

if sem_passes > 0 and seq_passes == 0:
    summary_lines.append("passes_total metriği sequence-first katmanda 0 kaldığı için build-up ve circulation üst katmanı eksik çalışıyor.")
if sem_shots > 0 and seq_shots == 0:
    summary_lines.append("shots_total metriği sequence-first katmanda 0 kaldığı için tehdit/bitiricilik üst katmanı eksik çalışıyor.")

out = {
    "mid": MID,
    "overall_status": overall,
    "sequence_metrics_source": str(metrics_path),
    "semantic_metrics_source": str(sem_path),
    "sequence_context": {
        "events_total": seq_events,
        "sequences_total": seq_sequences,
        "passes_total": seq_passes,
        "shots_total": seq_shots
    },
    "semantic_context": {
        "passes_total_sem": sem_passes,
        "shots_total_sem": sem_shots,
        "turnovers_sem": sem_turnovers,
        "recoveries_sem": sem_recoveries,
        "progressive_passes_sem": sem_progressive
    },
    "checks": checks,
    "summary": summary_lines,
    "recommended_action": (
        "canonical event -> metrics.json hattında pass/shot action mapping onarılmalı"
        if overall == "critical" else
        "sequence metric engine ile semantic mapping alanları karşılaştırılmalı"
    )
}

out_path = OUT_DIR / "consistency_report.json"
out_path.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

print(f"OK: out={out_path}")
print(f"OK: overall_status={overall}")
print(f"OK: checks={len(checks)}")
print("OK: sequence_truth_reconcile_pass")
