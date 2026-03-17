import json
import sys
from pathlib import Path
import numpy as np

if len(sys.argv) < 2:
    print("USAGE: hp_temporal_signal_factory_v1.py <mid>")
    raise SystemExit(1)

MID = sys.argv[1]
BASE = Path("tmp") / f"rebuild_{MID}"

events_path = BASE / "canonical_events.patched.json"
seq_path = BASE / "possession_sequences.patched.json"

def block(msg: str):
    print("BLOCK:", msg)
    raise SystemExit(2)

def load_json(path: Path):
    if not path.exists():
        block(f"missing_file={path}")
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception as e:
        block(f"json_load_error={path} err={e}")

def fnum(x):
    if x is None:
        return None
    try:
        return float(str(x).strip().replace(",", "."))
    except Exception:
        return None

def etype(ev):
    return str(
        ev.get("event_type")
        or ev.get("action_type")
        or ev.get("type")
        or ""
    ).strip().lower()

payload = load_json(events_path)
_ = load_json(seq_path)  # existence check; sequence file is part of pipeline contract

events = payload.get("events") or []
if not isinstance(events, list):
    block("events is not a list")

valid_times = []
for e in events:
    t = fnum(e.get("timestamp"))
    if t is None:
        t = fnum(e.get("time"))
    if t is None:
        minute = fnum(e.get("minute"))
        second = fnum(e.get("second"))
        if minute is not None and second is not None:
            t = minute * 60.0 + second
        elif second is not None:
            t = second

    if t is not None and t >= 0:
        valid_times.append(t)

events_total = len(events)
valid_timed_events = len(valid_times)
dropped_time_events = events_total - valid_timed_events

if valid_timed_events == 0:
    block("no_valid_event_times")

max_event_time_sec = float(np.floor(max(valid_times)))
signal_n_bins = int(max_event_time_sec) + 1
if signal_n_bins <= 0:
    signal_n_bins = 1

bins = np.arange(0, signal_n_bins + 1, 1, dtype=float)

def histogram_or_zeros(times):
    if len(times) == 0:
        return np.zeros(signal_n_bins, dtype=float)
    counts, _ = np.histogram(times, bins=bins)
    return counts.astype(float)

event_density_signal = histogram_or_zeros(valid_times)

attack_types = {
    "shot",
    "assist",
    "progressive_pass",
    "carry",
    "cross",
}

turnover_types = {
    "recovery",
    "interception",
    "tackle",
}

attack_times = []
turnover_times = []

for e in events:
    t = fnum(e.get("timestamp"))
    if t is None:
        t = fnum(e.get("time"))
    if t is None:
        minute = fnum(e.get("minute"))
        second = fnum(e.get("second"))
        if minute is not None and second is not None:
            t = minute * 60.0 + second
        elif second is not None:
            t = second

    if t is None or t < 0:
        continue

    kind = etype(e)

    if kind in attack_types:
        attack_times.append(t)

    if kind in turnover_types:
        turnover_times.append(t)

attack_burst_signal = histogram_or_zeros(attack_times)
turnover_pressure_proxy_signal = histogram_or_zeros(turnover_times)

if not (
    len(event_density_signal) == len(attack_burst_signal) == len(turnover_pressure_proxy_signal)
):
    block("signal_length_mismatch_factory")

out = {
    "schema": "HPFA_TEMPORAL_SIGNAL_FACTORY_V1",
    "mid": MID,
    "summary": {
        "events_total": events_total,
        "events_with_valid_time": valid_timed_events,
        "events_dropped_for_time": dropped_time_events,
        "signal_n_bins": signal_n_bins,
        "max_event_time_sec": max_event_time_sec,
        "attack_event_count": len(attack_times),
        "turnover_event_count": len(turnover_times),
    },
    "signals": {
        "event_density_signal": event_density_signal.astype(int).tolist(),
        "attack_burst_signal": attack_burst_signal.astype(int).tolist(),
        "turnover_pressure_proxy_signal": turnover_pressure_proxy_signal.astype(int).tolist(),
    },
}

out_path = BASE / "temporal_signals.v1.json"
with open(out_path, "w", encoding="utf-8") as f:
    json.dump(out, f, ensure_ascii=False, indent=2)

print("DONE_SIGNAL_FACTORY")
print("MID=" + MID)
print("OUT=" + str(out_path))
print("EVENTS_TOTAL=" + str(events_total))
print("VALID_TIMED_EVENTS=" + str(valid_timed_events))
print("DROPPED_TIME_EVENTS=" + str(dropped_time_events))
print("SIGNAL_N_BINS=" + str(signal_n_bins))
print("MAX_EVENT_TIME_SEC=" + str(max_event_time_sec))
print("ATTACK_EVENT_COUNT=" + str(len(attack_times)))
print("TURNOVER_EVENT_COUNT=" + str(len(turnover_times)))
print("LEN_EVENT_SIGNAL=" + str(len(event_density_signal)))
print("LEN_ATTACK_SIGNAL=" + str(len(attack_burst_signal)))
print("LEN_PRESS_SIGNAL=" + str(len(turnover_pressure_proxy_signal)))
