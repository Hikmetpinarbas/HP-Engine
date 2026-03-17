#!/data/data/com.termux/files/usr/bin/python3
# -*- coding: utf-8 -*-

import json
import math
import uuid

def read_json(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)

def read_jsonl(path):
    rows = []
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows

def first_non_empty(d, keys, default=None):
    for k in keys:
        if k in d and d[k] not in (None, "", [], {}):
            return d[k]
    return default

def safe_float(v, default=None):
    try:
        if v is None:
            return default
        return float(v)
    except Exception:
        return default

def confidence_band(v):
    if v >= 0.80:
        return "high"
    if v >= 0.60:
        return "medium"
    return "low"

def normalize_phase(v):
    s = str(v or "").strip().lower().replace("-", "_").replace(" ", "_")
    if not s:
        return "unknown_phase"

    mapping = {
        "build_up_pattern": "build_up",
        "build_up": "build_up",
        "sustained_build_up": "build_up",
        "settled_build_up": "build_up",
        "circulation_build_up": "build_up",

        "progression_pattern": "progression",
        "progression": "progression",
        "midfield_progression": "progression",

        "transition_pattern": "transition_to_attack",
        "transition": "transition_to_attack",
        "direct_transition": "transition_to_attack",
        "counter_attack": "transition_to_attack",
        "transition_attack": "transition_to_attack",
        "direct_attack": "transition_to_attack",
        "fast_break": "transition_to_attack",

        "transition_to_defense": "transition_to_defense",
        "defensive_transition": "transition_to_defense",

        "pressing_pattern": "pressing",
        "pressing": "pressing",
        "high_press": "pressing",
        "counterpress": "pressing",
        "counter_press": "pressing",

        "restart": "restart",
        "set_piece": "restart"
    }
    return mapping.get(s, s)

def normalize_time_slice(v):
    s = str(v or "").strip().lower()
    if not s:
        return "full_match"
    return s.replace("-", "_").replace(" ", "_")

def normalize_game_state(v):
    s = str(v or "").strip().lower()
    if not s:
        return "unknown_state"
    return s.replace("-", "_").replace(" ", "_")

def infer_zone_from_xy(x, y):
    x = safe_float(x, None)
    y = safe_float(y, None)
    if x is None or y is None:
        return "unknown_zone"

    if x >= 88 and 24 <= y <= 44:
        return "box"
    if 70 <= x < 88 and 24 <= y <= 44:
        return "zone14"

    if y < 13.6:
        lateral = "left_wing"
    elif y < 27.2:
        lateral = "left_half_space"
    elif y < 40.8:
        lateral = "central_corridor"
    elif y < 54.4:
        lateral = "right_half_space"
    else:
        lateral = "right_wing"

    if x < 35:
        return "own_third"
    if x < 70:
        return lateral if lateral in ["left_wing", "left_half_space", "right_half_space", "right_wing"] else "middle_third"
    return lateral

def normalize_zone(v, fallback_x=None, fallback_y=None):
    s = str(v or "").strip().lower().replace("-", "_").replace(" ", "_")
    if s:
        mapping = {
            "lhs": "left_half_space",
            "rhs": "right_half_space",
            "left": "left_wing",
            "right": "right_wing",
            "centre": "central_corridor",
            "center": "central_corridor",
            "central": "central_corridor"
        }
        return mapping.get(s, s)
    return infer_zone_from_xy(fallback_x, fallback_y)

def build_sequence_index(sequences):
    idx = {}
    for seq in sequences:
        sid = str(first_non_empty(seq, ["sequence_id"], ""))
        if sid:
            idx[sid] = seq
    return idx

def derive_pattern_metrics(pattern):
    dm = pattern.get("derived_metrics", {}) or {}
    metric_ids = []
    metric_values = {
        "event_count": None,
        "duration_sec": None,
        "progression_m": None
    }

    if "event_count" in dm and dm["event_count"] is not None:
        metric_values["event_count"] = int(dm["event_count"])
        metric_ids.append(f"metric_event_count_{dm['event_count']}")

    if "duration_sec" in dm and dm["duration_sec"] is not None:
        metric_values["duration_sec"] = round(float(dm["duration_sec"]), 1)
        metric_ids.append(f"metric_duration_{round(float(dm['duration_sec']), 1)}")

    if "progression_m" in dm and dm["progression_m"] is not None:
        metric_values["progression_m"] = round(float(dm["progression_m"]), 1)
        metric_ids.append(f"metric_progression_{round(float(dm['progression_m']), 1)}")

    return metric_ids, metric_values

def summarize_metric_values(metric_value_rows, pattern_count):
    event_counts = [x["event_count"] for x in metric_value_rows if x.get("event_count") is not None]
    durations = [x["duration_sec"] for x in metric_value_rows if x.get("duration_sec") is not None]
    progressions = [x["progression_m"] for x in metric_value_rows if x.get("progression_m") is not None]

    summary = {
        "pattern_count": pattern_count,
        "event_count_min": min(event_counts) if event_counts else None,
        "event_count_max": max(event_counts) if event_counts else None,
        "event_count_avg": round(sum(event_counts) / len(event_counts), 2) if event_counts else None,
        "duration_sec_min": min(durations) if durations else None,
        "duration_sec_max": max(durations) if durations else None,
        "duration_sec_avg": round(sum(durations) / len(durations), 2) if durations else None,
        "progression_m_min": min(progressions) if progressions else None,
        "progression_m_max": max(progressions) if progressions else None,
        "progression_m_avg": round(sum(progressions) / len(progressions), 2) if progressions else None
    }
    return summary

def pattern_obs_type_and_text(pattern_type):
    p = str(pattern_type or "").lower()
    if "build" in p:
        return "build_up_pattern_presence", "Takım build-up fazında tekrar eden kurulum örüntüsü gösterdi."
    if "progress" in p:
        return "progression_pattern_presence", "Takım progresyon fazında tekrar eden ilerleme örüntüsü gösterdi."
    if "transition" in p or "counter" in p or "direct_attack" in p:
        return "transition_pattern_presence", "Takım geçiş anlarında tekrar eden örüntü gösterdi."
    if "press" in p:
        return "pressing_pattern_presence", "Takım baskı fazında tekrar eden örüntü gösterdi."
    return "generic_pattern_signal", "Takım belirli bir tekrar eden örüntü sinyali gösterdi."

def aggregate_pattern_observations(patterns, sequence_index, thresholds, match_id_override=None, team_id_override=None):
    min_pattern_conf = float(thresholds.get("pattern_observation_min_confidence", 0.45))
    groups = {}

    for pat in patterns:
        conf = float(pat.get("confidence", 0.5))
        if conf < min_pattern_conf:
            continue

        pattern_type = str(first_non_empty(pat, ["pattern_type"], "unknown_pattern"))
        obs_type, text = pattern_obs_type_and_text(pattern_type)

        seq_id = str(first_non_empty(pat, ["sequence_id"], ""))
        seq = sequence_index.get(seq_id, {})

        phase = normalize_phase(first_non_empty(pat, ["pattern_type"], first_non_empty(seq, ["phase_hint_mode", "sequence_type"], None)))
        zone = normalize_zone(
            first_non_empty(pat, ["zone", "zone_id", "corridor", "channel"], None),
            first_non_empty(seq, ["end_x", "start_x"], None),
            first_non_empty(seq, ["end_y", "start_y"], None)
        )

        context = {
            "phase": phase,
            "zone": zone,
            "time_slice": normalize_time_slice(first_non_empty(pat, ["time_slice"], None)),
            "game_state": normalize_game_state(first_non_empty(pat, ["game_state"], None))
        }

        team_id = team_id_override or pat.get("team_id") or seq.get("team_id") or "unknown_team"
        match_id = match_id_override or pat.get("match_id") or seq.get("match_id") or "unknown_match"

        key = (
            str(team_id),
            str(match_id),
            context["phase"],
            context["zone"],
            context["time_slice"],
            context["game_state"],
            obs_type
        )

        bucket = groups.setdefault(key, {
            "team_id": team_id,
            "match_id": match_id,
            "context": context,
            "observation_type": obs_type,
            "text": text,
            "pattern_ids": [],
            "sequence_ids": [],
            "metric_ids": [],
            "metric_value_rows": [],
            "confidences": [],
            "notes": []
        })

        metric_ids, metric_values = derive_pattern_metrics(pat)

        bucket["pattern_ids"].append(pat.get("pattern_id"))
        if seq_id:
            bucket["sequence_ids"].append(seq_id)
        bucket["metric_ids"].extend(metric_ids)
        bucket["metric_value_rows"].append(metric_values)
        bucket["confidences"].append(conf)

        bucket["notes"].append(f"pattern_type={pattern_type}")
        bucket["notes"].append(f"sequence_id={seq_id}")
        bucket["notes"].append(f"derived_phase={phase}")
        bucket["notes"].append(f"derived_zone={zone}")

    observations = []
    for _, bucket in groups.items():
        sample_size = len(bucket["pattern_ids"])
        avg_conf = sum(bucket["confidences"]) / max(sample_size, 1)
        size_bonus = min(0.18, math.log1p(sample_size) * 0.05)

        support = min(1.0, avg_conf + size_bonus)
        confidence = min(0.90, 0.28 + avg_conf * 0.34 + size_bonus)
        impact = min(0.90, 0.24 + avg_conf * 0.38 + size_bonus)

        metric_summary = summarize_metric_values(bucket["metric_value_rows"], sample_size)

        observations.append({
            "observation_id": f"obs_{uuid.uuid4().hex[:12]}",
            "match_id": bucket["match_id"],
            "team_id": bucket["team_id"],
            "claim_stage": "observation",
            "phase": bucket["context"]["phase"],
            "zone": bucket["context"]["zone"],
            "time_slice": bucket["context"]["time_slice"],
            "game_state": bucket["context"]["game_state"],
            "observation_type": bucket["observation_type"],
            "supporting_sequence_ids": sorted(set([x for x in bucket["sequence_ids"] if x])),
            "supporting_pattern_ids": sorted(set([x for x in bucket["pattern_ids"] if x])),
            "supporting_metric_ids": sorted(set([x for x in bucket["metric_ids"] if x])),
            "metric_evidence_summary": metric_summary,
            "support_score": round(support, 4),
            "sample_size": sample_size,
            "confidence": round(confidence, 4),
            "confidence_band": confidence_band(confidence),
            "impact": round(impact, 4),
            "mechanism_hint": None,
            "treatment_hint": None,
            "text": bucket["text"],
            "evidence_notes": sorted(set(bucket["notes"])),
            "falsifiers": [],
            "invalidators": [],
            "abstain": False,
            "abstention_reason": None
        })

    return observations

def generate_observations(
    sequences_path,
    patterns_path,
    metrics_base_path,
    metrics_team_path,
    metrics_context_path,
    observation_registry_path,
    thresholds_path,
    match_id_override=None,
    team_id_override=None
):
    sequences = read_jsonl(sequences_path)
    patterns = read_jsonl(patterns_path)
    thresholds = read_json(thresholds_path)

    sequence_index = build_sequence_index(sequences)

    observations = aggregate_pattern_observations(
        patterns=patterns,
        sequence_index=sequence_index,
        thresholds=thresholds,
        match_id_override=match_id_override,
        team_id_override=team_id_override
    )

    observations = sorted(
        observations,
        key=lambda x: (
            -float(x.get("impact", 0.0)),
            -float(x.get("confidence", 0.0)),
            -int(x.get("sample_size", 0))
        )
    )

    return observations
