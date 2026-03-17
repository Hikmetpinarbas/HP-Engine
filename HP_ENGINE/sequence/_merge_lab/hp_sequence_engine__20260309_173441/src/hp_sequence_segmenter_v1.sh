#!/data/data/com.termux/files/usr/bin/bash
set -euo pipefail

[ -f "$HOME/hpfa/tools/hp_paths_env_v1.sh" ] && source "$HOME/hpfa/tools/hp_paths_env_v1.sh"

MATCH_ID="${1:-}"
SRC_CSV="${2:-}"

[ -n "$MATCH_ID" ] || { echo "BLOCK: usage: hp_sequence_segmenter_v1.sh <MATCH_ID> <CANONICAL_CSV>" 1>&2; exit 2; }
[ -n "$SRC_CSV" ] || { echo "BLOCK: missing canonical csv path" 1>&2; exit 2; }
[ -f "$SRC_CSV" ] || { echo "BLOCK: file not found -> $SRC_CSV" 1>&2; exit 2; }

OUT_DIR="$HP_L2/$MATCH_ID"
mkdir -p "$OUT_DIR"

SORTED="$OUT_DIR/events.sorted.csv"
ENRICHED="$OUT_DIR/events.enriched.csv"
SEQ_CSV="$OUT_DIR/sequences.csv"
SEQ_EVENTS="$OUT_DIR/sequence_events.csv"
SEQ_REPORT="$OUT_DIR/sequence_report.json"
SEQ_GATES="$OUT_DIR/sequence_gate_results.json"
SEQ_AUDIT="$OUT_DIR/sequence_audit.log"

EVENT_MAP="$HP_CONTRACTS/sequence/hpfa_event_class_map_v1.tsv"
BOUNDARY_MAP="$HP_CONTRACTS/sequence/hpfa_boundary_lexicon_v1.tsv"

[ -f "$EVENT_MAP" ] || { echo "BLOCK: missing event class map -> $EVENT_MAP" 1>&2; exit 2; }
[ -f "$BOUNDARY_MAP" ] || { echo "BLOCK: missing boundary lexicon -> $BOUNDARY_MAP" 1>&2; exit 2; }

echo "OK: match_id=$MATCH_ID" | tee "$SEQ_AUDIT"
echo "OK: source=$SRC_CSV" | tee -a "$SEQ_AUDIT"

# --- schema gate ---
REQ_COLS="match_id,event_uid,period,t_start_sec,team_id,action,result,x,y,is_marker"

python3 - "$SRC_CSV" "$SEQ_GATES" "$REQ_COLS" <<'PY'
import csv, json, sys
src, out_json, req = sys.argv[1], sys.argv[2], sys.argv[3].split(",")
with open(src, encoding="utf-8") as f:
    r = csv.DictReader(f)
    cols = r.fieldnames or []
missing = [c for c in req if c not in cols]
out = {
    "status": "PASS" if not missing else "BLOCK",
    "required_columns": req,
    "present_columns": cols,
    "missing_columns": missing
}
with open(out_json, "w", encoding="utf-8") as f:
    json.dump(out, f, ensure_ascii=False, indent=2)
print(out["status"])
if missing:
    raise SystemExit(2)
PY

echo "OK: schema_gate=pass" | tee -a "$SEQ_AUDIT"

# --- sort canonical events deterministically ---
python3 - "$SRC_CSV" "$SORTED" <<'PY'
import csv, sys
src, dst = sys.argv[1], sys.argv[2]

def keyfn(r):
    return (
        str(r.get("match_id","")),
        int(float(r.get("period") or 0)),
        float(r.get("t_start_sec") or 0),
        str(r.get("event_uid",""))
    )

with open(src, encoding="utf-8") as f:
    rows = list(csv.DictReader(f))
rows.sort(key=keyfn)

with open(dst, "w", encoding="utf-8", newline="") as f:
    w = csv.DictWriter(f, fieldnames=rows[0].keys())
    w.writeheader()
    w.writerows(rows)
PY

echo "OK: sorted=$SORTED" | tee -a "$SEQ_AUDIT"

# --- enrich with event_class + boundary_type ---
python3 - "$SORTED" "$ENRICHED" "$EVENT_MAP" "$BOUNDARY_MAP" <<'PY'
import csv, sys

src, dst, event_map_path, boundary_map_path = sys.argv[1:5]

event_class = {}
with open(event_map_path, encoding="utf-8") as f:
    r = csv.DictReader(f, delimiter="\t")
    for row in r:
        event_class[row["action"]] = row["event_class"]

boundary_map = {}
with open(boundary_map_path, encoding="utf-8") as f:
    r = csv.DictReader(f, delimiter="\t")
    for row in r:
        boundary_map[row["action"]] = (row["boundary_type"], row["reason"])

with open(src, encoding="utf-8") as f:
    rows = list(csv.DictReader(f))

fieldnames = list(rows[0].keys()) + ["event_class", "boundary_type", "boundary_reason"]

for row in rows:
    act = row.get("action", "unknown")
    row["event_class"] = event_class.get(act, "unknown")
    bt, br = boundary_map.get(act, ("none", ""))
    row["boundary_type"] = bt
    row["boundary_reason"] = br

with open(dst, "w", encoding="utf-8", newline="") as f:
    w = csv.DictWriter(f, fieldnames=fieldnames)
    w.writeheader()
    w.writerows(rows)
PY

echo "OK: enriched=$ENRICHED" | tee -a "$SEQ_AUDIT"

# --- sequence segmentation skeleton ---
python3 - "$ENRICHED" "$SEQ_CSV" "$SEQ_EVENTS" <<'PY'
import csv, sys, math

src, seq_csv, seq_events_csv = sys.argv[1:4]

def zone_of(x, y):
    try:
        x = float(x); y = float(y)
    except:
        return "UNK"
    x_bin = min(5, max(0, int(x // (105/6))))
    y_bin = min(3, max(0, int(y // (68/4))))
    return f"Z{x_bin}{y_bin}"

def f(v, default=0.0):
    try:
        return float(v)
    except:
        return default

rows = list(csv.DictReader(open(src, encoding="utf-8")))
if not rows:
    raise SystemExit("BLOCK: no rows")

seqs = []
seq_events = []

current = None
seq_num = 0

def start_new(row, reason):
    global seq_num
    seq_num += 1
    return {
        "sequence_id": f"seq_{seq_num:06d}",
        "match_id": row["match_id"],
        "team_id": row["team_id"],
        "period": row["period"],
        "start_event_uid": row["event_uid"],
        "end_event_uid": row["event_uid"],
        "start_time": f(row["t_start_sec"]),
        "end_time": f(row["t_start_sec"]),
        "event_count": 0,
        "pass_count": 0,
        "carry_count": 0,
        "start_x": f(row["x"]),
        "start_y": f(row["y"]),
        "end_x": f(row["x"]),
        "end_y": f(row["y"]),
        "start_zone": zone_of(row["x"], row["y"]),
        "end_zone": zone_of(row["x"], row["y"]),
        "start_reason": reason,
        "end_reason": "",
        "terminal_result": "",
        "is_restart_sequence": "true" if row.get("boundary_type") == "restart" else "false",
    }

def finalize(cur, reason):
    cur["end_reason"] = reason
    cur["duration"] = max(0.0, cur["end_time"] - cur["start_time"])
    cur["progression_distance"] = round(cur["end_x"] - cur["start_x"], 3)
    cur["vertical_progression"] = round(cur["end_x"] - cur["start_x"], 3)
    cur["width_usage"] = round(abs(cur["end_y"] - cur["start_y"]), 3)
    cur["quality_state"] = "PASS" if cur["duration"] >= 0 else "BLOCK"
    conf = 1.0
    if cur["event_count"] <= 1:
        conf -= 0.15
    if cur["duration"] == 0:
        conf -= 0.10
    cur["confidence"] = round(max(0.0, min(1.0, conf)), 2)
    seqs.append(cur)

for i, row in enumerate(rows):
    team_id = row["team_id"]
    action = row["action"]
    event_class = row["event_class"]
    boundary_type = row["boundary_type"]
    boundary_reason = row["boundary_reason"]
    t = f(row["t_start_sec"])

    if current is None:
        current = start_new(row, "stream_start")

    # hard boundary marker handling
    if event_class == "marker":
        current["end_event_uid"] = row["event_uid"]
        current["end_time"] = t
        current["end_x"] = f(row["x"])
        current["end_y"] = f(row["y"])
        current["end_zone"] = zone_of(row["x"], row["y"])
        current["terminal_result"] = action
        finalize(current, "marker_boundary")
        current = None
        continue

    # confirmed opponent control: very conservative v1
    next_team_changed = (team_id != current["team_id"] and event_class in {"controlled_progression","controlled_circulation","defensive_action","restart"})
    if next_team_changed:
        finalize(current, "confirmed_turnover")
        current = start_new(row, "confirmed_turnover")

    # restart boundary
    elif boundary_type == "restart" and current["event_count"] > 0:
        finalize(current, boundary_reason or "restart")
        current = start_new(row, boundary_reason or "restart")

    # timeout boundary
    elif t - current["end_time"] > 15.0:
        finalize(current, "timeout")
        current = start_new(row, "timeout")

    # append row
    current["end_event_uid"] = row["event_uid"]
    current["end_time"] = t
    current["end_x"] = f(row["x"])
    current["end_y"] = f(row["y"])
    current["end_zone"] = zone_of(row["x"], row["y"])
    current["event_count"] += 1
    if action == "pass":
        current["pass_count"] += 1
    if action in {"carry", "dribble"}:
        current["carry_count"] += 1
    if event_class == "terminal":
        current["terminal_result"] = action

    seq_events.append({
        "sequence_id": current["sequence_id"],
        "event_uid": row["event_uid"],
        "team_id": row["team_id"],
        "action": row["action"],
        "event_class": row["event_class"],
        "t_start_sec": row["t_start_sec"],
        "x": row["x"],
        "y": row["y"],
    })

    # hard boundary after append
    if boundary_type == "hard":
        finalize(current, boundary_reason or "hard_boundary")
        current = None

if current is not None:
    finalize(current, "stream_end")

seq_fields = [
    "sequence_id","match_id","team_id","period","start_event_uid","end_event_uid",
    "start_time","end_time","duration","event_count","pass_count","carry_count",
    "start_x","start_y","end_x","end_y","start_zone","end_zone",
    "progression_distance","vertical_progression","width_usage",
    "terminal_result","end_reason","start_reason","is_restart_sequence",
    "confidence","quality_state"
]

with open(seq_csv, "w", encoding="utf-8", newline="") as f:
    w = csv.DictWriter(f, fieldnames=seq_fields)
    w.writeheader()
    w.writerows(seqs)

seq_event_fields = ["sequence_id","event_uid","team_id","action","event_class","t_start_sec","x","y"]
with open(seq_events_csv, "w", encoding="utf-8", newline="") as f:
    w = csv.DictWriter(f, fieldnames=seq_event_fields)
    w.writeheader()
    w.writerows(seq_events)

print(f"OK: sequences={len(seqs)}")
print(f"OK: sequence_events={len(seq_events)}")
PY

echo "OK: sequences=$SEQ_CSV" | tee -a "$SEQ_AUDIT"
echo "OK: sequence_events=$SEQ_EVENTS" | tee -a "$SEQ_AUDIT"

# --- sequence report summary ---
python3 - "$SEQ_CSV" "$SEQ_REPORT" <<'PY'
import csv, json, sys, statistics as st
src, dst = sys.argv[1], sys.argv[2]
rows = list(csv.DictReader(open(src, encoding="utf-8")))
dur = [float(r["duration"]) for r in rows] if rows else []
prog = [float(r["progression_distance"]) for r in rows] if rows else []
out = {
    "status": "PASS",
    "sequences_total": len(rows),
    "avg_duration": round(st.mean(dur), 3) if dur else 0,
    "avg_progression_distance": round(st.mean(prog), 3) if prog else 0,
}
with open(dst, "w", encoding="utf-8") as f:
    json.dump(out, f, ensure_ascii=False, indent=2)
print("OK: report_written")
PY

echo "OK: sequence_report=$SEQ_REPORT" | tee -a "$SEQ_AUDIT"
echo "OK: hp_sequence_segmenter_v1_pass" | tee -a "$SEQ_AUDIT"
