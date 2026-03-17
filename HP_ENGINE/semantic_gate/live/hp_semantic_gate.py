#!/usr/bin/env python3
import json
import sys
import time

def usage(code=0):
    print("USAGE: hp_semantic_gate.py <mid> <claims_json> <out_json>")
    raise SystemExit(code)

def block(msg):
    print("BLOCK:", msg)
    raise SystemExit(2)

def load_json(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        block(f"missing_file={path}")
    except Exception as e:
        block(f"json_load_error={path} err={e}")

def fnum(x, default=0.0):
    try:
        if x is None or x == "":
            return default
        return float(x)
    except Exception:
        return default

def normalize_term(s):
    if s is None:
        return ""
    s = str(s).strip().lower()
    s = s.replace("_", " ")
    s = s.replace("  ", " ")
    return s

ALIASES = {
    "half space": "half-space",
    "half-space": "half-space",
    "halfspace": "half-space",
    "momemtum": "momentum",
    "momentum": "momentum",
    "tempo score": "tempo_score",
    "tempo": "tempo",
    "shot sequence rate": "shot_sequence_rate",
    "shot-sequence rate": "shot_sequence_rate",
    "direct sustained delta": "direct_sustained_delta",
    "phase rupture index": "phase_rupture_index",
    "central progression": "central_progression",
    "transition attack": "transition_attack",
    "sustained possession": "sustained_possession",
    "switch attack": "switch_attack"
}

VALID_LAYERS = {
    "events",
    "sequences",
    "structures",
    "patterns",
    "metrics",
    "temporal_metrics",
    "semantic_gate",
    "moments",
    "chain_impact",
    "reports"
}

def canonicalize_term(term_raw):
    base = normalize_term(term_raw)
    if base in ALIASES:
        return ALIASES[base]
    return base

def decide_claim(layer, evidence_count, confidence):
    layer_valid = layer in VALID_LAYERS
    evidence_ok = evidence_count >= 1
    confidence_ok = confidence >= 0.70

    if layer_valid and evidence_count >= 1 and confidence >= 0.70:
        return "eligible", layer_valid, evidence_ok, confidence_ok

    review_condition = (
        layer_valid and
        (
            (evidence_count >= 1 and 0.45 <= confidence < 0.70) or
            (evidence_count == 0 and confidence >= 0.80)
        )
    )
    if review_condition:
        return "review", layer_valid, evidence_ok, confidence_ok

    return "blocked", layer_valid, evidence_ok, confidence_ok

def main():
    argv = sys.argv[1:]
    if not argv or argv[0] in ("-h", "--help"):
        usage(0)
    if len(argv) < 3:
        usage(1)

    mid, claims_json, out_json = argv[:3]

    doc = load_json(claims_json)
    claims = doc.get("claims") or []

    if not isinstance(claims, list):
        block("claims is not a list")

    out_claims = []
    eligible_n = 0
    review_n = 0
    blocked_n = 0

    for i, c in enumerate(claims, start=1):
        if not isinstance(c, dict):
            continue

        raw_term = c.get("term_raw") or c.get("term") or ""
        canonical = canonicalize_term(raw_term)
        layer = str(c.get("layer") or "").strip()
        evidence_count = int(fnum(c.get("evidence_count"), 0))
        confidence = round(fnum(c.get("confidence"), 0.0), 4)

        claim_state, layer_valid, evidence_ok, confidence_ok = decide_claim(
            layer, evidence_count, confidence
        )

        if claim_state == "eligible":
            eligible_n += 1
        elif claim_state == "review":
            review_n += 1
        else:
            blocked_n += 1

        out_claims.append({
            "claim_id": c.get("claim_id", i),
            "term_raw": raw_term,
            "term_canonical": canonical,
            "layer": layer,
            "layer_valid": layer_valid,
            "evidence_count": evidence_count,
            "confidence": confidence,
            "claim_state": claim_state,
            "reasons": {
                "valid_layer": layer_valid,
                "evidence_ok": evidence_ok,
                "confidence_ok": confidence_ok
            }
        })

    out = {
        "schema": "HPFA_SEMANTIC_GATE_V2",
        "mid": mid,
        "created_at_unix": int(time.time()),
        "inputs": {
            "claims_json": claims_json
        },
        "summary": {
            "claims_total": len(out_claims),
            "eligible_count": eligible_n,
            "review_count": review_n,
            "blocked_count": blocked_n
        },
        "claims": out_claims
    }

    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)

    print("OK: wrote", out_json)
    print("SUMMARY::claims_total=" + str(len(out_claims)))
    print("SUMMARY::eligible_count=" + str(eligible_n))
    print("SUMMARY::review_count=" + str(review_n))
    print("SUMMARY::blocked_count=" + str(blocked_n))

if __name__ == "__main__":
    main()
