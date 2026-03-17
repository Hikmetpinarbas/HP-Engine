#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import argparse
import json
import os
import sys
import uuid
import re
from collections import defaultdict, Counter

ALLOWED_ACTION_VERBS = {
    "reduce", "deny", "force", "protect",
    "accelerate", "delay", "isolate", "overload"
}

FORBIDDEN_PATTERNS = [
    r"\bkesin\b",
    r"\bgaranti\b",
    r"\bmutlak\b",
    r"\btek doğru\b",
    r"\basla\b",
    r"\bdaima\b"
]

LIGHT_WARN_CODES = {
    "sequence_low_event_count_line",
    "micro_residue_warning",
    "low_importance_warning",
    "boundary_orphan_micro"
}

def read_json(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)

def read_jsonl(path):
    rows = []
    with open(path, "r", encoding="utf-8") as f:
        for idx, line in enumerate(f, start=1):
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError as exc:
                raise ValueError(f"JSONL parse error at {path}:{idx}: {exc}")
    return rows

def safe_write_json(path, obj):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)

def safe_write_text(path, text):
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)

def first_non_empty(d, keys, default=None):
    for k in keys:
        if k in d and d[k] not in (None, "", [], {}):
            return d[k]
    return default

def normalize_status(value):
    if value is None:
        return ""
    return str(value).strip().upper()

def normalize_list(value):
    if value is None:
        return []
    if isinstance(value, list):
        return value
    if isinstance(value, tuple):
        return list(value)
    return [value]

def to_str_set(values):
    return {str(v) for v in normalize_list(values) if v not in (None, "")}

def load_optional_json_or_jsonl(path):
    if not path:
        return None
    if not os.path.exists(path):
        return None
    if path.endswith(".jsonl"):
        return read_jsonl(path)
    return read_json(path)

def parse_validation_report(path):
    """
    Kabul edilen formatlar:
    - json
    - txt/log
    Beklenen minimum:
      status = PASS/WARN/FAIL
    """
    if not path or not os.path.exists(path):
        return {
            "status": "FAIL",
            "warnings": [],
            "reason": "validation_result_missing"
        }

    if path.endswith(".json"):
        data = read_json(path)
        status = normalize_status(first_non_empty(data, ["status", "STATUS"], "FAIL"))
        warnings = normalize_list(first_non_empty(data, ["warnings", "warning_codes", "warning_list"], []))
        reason = first_non_empty(data, ["reason", "message", "summary"], "")
        return {
            "status": status,
            "warnings": [str(x) for x in warnings],
            "reason": str(reason or "")
        }

    text = open(path, "r", encoding="utf-8", errors="ignore").read()
    status = "FAIL"
    m = re.search(r"\bSTATUS\s*=\s*(PASS|WARN|FAIL)\b", text, re.IGNORECASE)
    if m:
        status = m.group(1).upper()
    else:
        if re.search(r"\bPASS\b", text):
            status = "PASS"
        elif re.search(r"\bWARN\b", text):
            status = "WARN"
        elif re.search(r"\bFAIL\b", text):
            status = "FAIL"

    warnings = re.findall(r"\b([A-Za-z0-9_]*warning[A-Za-z0-9_]*|sequence_low_event_count_line|boundary_orphan_micro)\b", text, re.IGNORECASE)
    warnings = [w.strip() for w in warnings if w.strip()]

    return {
        "status": status,
        "warnings": warnings,
        "reason": text[:800]
    }

def validation_is_acceptable(vr):
    status = normalize_status(vr.get("status"))
    warnings = {str(w).strip() for w in vr.get("warnings", [])}

    if status == "PASS":
        return True, "validation_pass"
    if status == "WARN":
        unknown = warnings - LIGHT_WARN_CODES
        if not unknown:
            return True, "validation_light_warn"
        return False, f"validation_warn_not_light:{','.join(sorted(unknown))}"
    return False, "validation_fail"

def build_index(records, preferred_keys):
    idx = {}
    if not isinstance(records, list):
        return idx
    for row in records:
        if not isinstance(row, dict):
            continue
        rid = first_non_empty(row, preferred_keys, None)
        if rid is not None:
            idx[str(rid)] = row
    return idx

def detect_conflicts(claims):
    """
    Basit conflict mantığı:
    aynı domain içinde açıkça zıt etiket çiftleri varsa strong conflict say.
    """
    labels = [str(first_non_empty(c, ["claim_label", "label", "claim_name", "name"], "")).lower() for c in claims]
    joined = " || ".join(labels)

    conflict_pairs = [
        ("build_up_stable", "build_up_fragile"),
        ("transition_reliance", "transition_weak"),
        ("pressing_effective", "pressing_ineffective"),
        ("central_progression_strong", "central_progression_weak"),
    ]

    hits = []
    for a, b in conflict_pairs:
        if a in joined and b in joined:
            hits.append((a, b))
    return hits

def classify_claim_domain(claim):
    claim_type = str(first_non_empty(claim, ["claim_type", "type"], "")).lower()
    label = str(first_non_empty(claim, ["claim_label", "label", "claim_name", "name"], "")).lower()
    text = f"{claim_type} {label}"

    if "press" in text:
        return "pressing"
    if "build" in text:
        return "build_up"
    if "progress" in text:
        return "progression"
    if "transition" in text or "regain" in text:
        return "transition"
    if "direct" in text:
        return "direct_play"
    return "general"

def action_from_domain(domain):
    mapping = {
        "pressing": [
            {"verb": "delay", "target": "first_phase_build", "condition": "rakibin kısa kurulum ısrarı sürerse"},
            {"verb": "force", "target": "wide_release", "condition": "merkez baskı penceresi açılırsa"},
            {"verb": "protect", "target": "rest_defense_shape", "condition": "ilk baskı hattı öne çıktığında"},
        ],
        "build_up": [
            {"verb": "deny", "target": "central_progression", "condition": "rakip ilk iki hat arasında bağlantı kuruyorsa"},
            {"verb": "force", "target": "wide_release", "condition": "merkez bağlantıları erken kırılabiliyorsa"},
            {"verb": "protect", "target": "second_ball_zone", "condition": "uzun çıkışa zorlama hedefleniyorsa"},
        ],
        "progression": [
            {"verb": "reduce", "target": "halfspace_entry", "condition": "yarı alan bağlantıları tekrar ediyorsa"},
            {"verb": "deny", "target": "zone14_access", "condition": "merkez üçüncü bölge girişi artıyorsa"},
            {"verb": "isolate", "target": "carrier_support", "condition": "taşıyıcı çevre desteği yüksekse"},
        ],
        "transition": [
            {"verb": "reduce", "target": "central_turnovers", "condition": "top kaybı sonrası dikey ceza riski artıyorsa"},
            {"verb": "delay", "target": "first_pass_after_loss", "condition": "rakip ilk pası hızla öne oynuyorsa"},
            {"verb": "protect", "target": "rest_defense_shape", "condition": "regain-chain yoğunluğu belirginse"},
        ],
        "direct_play": [
            {"verb": "protect", "target": "second_ball_zone", "condition": "doğrudan oyun terminal yaklaşımı yaratıyorsa"},
            {"verb": "delay", "target": "release_pass", "condition": "erken uzun top tetikleniyorsa"},
            {"verb": "overload", "target": "ball_landing_zone", "condition": "ikinci top rekabeti belirleyiciyse"},
        ],
        "general": [
            {"verb": "protect", "target": "rest_defense_shape", "condition": "kanıt parçalı ama yön sinyali varsa"},
            {"verb": "delay", "target": "first_progressive_action", "condition": "erken tempo kırılması değer üretecekse"},
        ],
    }
    return mapping.get(domain, mapping["general"])

def sanitize_action(action):
    verb = action.get("verb", "").strip()
    if verb not in ALLOWED_ACTION_VERBS:
        return None
    return {
        "verb": verb,
        "target": str(action.get("target", "")).strip(),
        "condition": str(action.get("condition", "")).strip(),
        "invalidators": normalize_list(action.get("invalidators", [])),
    }

def resolve_supporting_ids(claim, patterns_idx, metrics_idx, structures_idx):
    claim_id = str(first_non_empty(claim, ["claim_id", "id"], str(uuid.uuid4())))
    supporting_pattern_ids = list(to_str_set(first_non_empty(claim, [
        "supporting_pattern_ids", "pattern_ids", "patterns", "supporting_patterns"
    ], [])))
    supporting_metric_ids = list(to_str_set(first_non_empty(claim, [
        "supporting_metric_ids", "metric_ids", "metrics", "supporting_metrics"
    ], [])))
    supporting_structure_ids = list(to_str_set(first_non_empty(claim, [
        "supporting_structure_ids", "structure_ids", "structures", "supporting_structures"
    ], [])))

    # ids varsa referenced resolution yapılır; serbest tarama yok
    resolved_patterns = [patterns_idx[x] for x in supporting_pattern_ids if x in patterns_idx]
    resolved_metrics = [metrics_idx[x] for x in supporting_metric_ids if x in metrics_idx]
    resolved_structures = [structures_idx[x] for x in supporting_structure_ids if x in structures_idx]

    # supporting ids hiç yoksa grounded sayma
    grounded = bool(supporting_pattern_ids or supporting_metric_ids or supporting_structure_ids)

    return {
        "claim_id": claim_id,
        "supporting_pattern_ids": supporting_pattern_ids,
        "supporting_metric_ids": supporting_metric_ids,
        "supporting_structure_ids": supporting_structure_ids,
        "resolved_patterns_count": len(resolved_patterns),
        "resolved_metrics_count": len(resolved_metrics),
        "resolved_structures_count": len(resolved_structures),
        "grounded": grounded
    }

def summarize_profile(domains_counter):
    if not domains_counter:
        return "Yeterli grounded claim olmadığı için takım profili sınırlı okunabildi."

    top_domain, count = domains_counter.most_common(1)[0]

    mapping = {
        "pressing": "Takım baskı temelli oyun sinyali veriyor.",
        "build_up": "Takım yerleşik kurulum odaklı sinyal veriyor.",
        "progression": "Takım progresyon yapısı üzerinden okunabilir görünüyor.",
        "transition": "Takım geçiş odaklı tehdit sinyali veriyor.",
        "direct_play": "Takım daha doğrudan oyun eğilimi gösteriyor.",
        "general": "Takımın profili parçalı ama yönlü bir oyun sinyali veriyor."
    }
    sentence = mapping.get(top_domain, mapping["general"])

    if count >= 3:
        return sentence
    return sentence.replace("veriyor", "veriyor gibi görünüyor")

def compute_confidence(num_grounded_claims, support_density):
    if num_grounded_claims <= 0:
        return "low"
    if num_grounded_claims == 1:
        return "low"
    if num_grounded_claims == 2:
        return "medium"
    if num_grounded_claims >= 3:
        return "high" if support_density >= 2 else "medium"
    return "low"

def has_forbidden_language(text):
    text = str(text or "").lower()
    for p in FORBIDDEN_PATTERNS:
        if re.search(p, text, re.IGNORECASE):
            return True
    return False

def build_text_report(report):
    lines = []
    lines.append("HPFA TACTICAL INTELLIGENCE REPORT v0.1")
    lines.append("=" * 60)
    lines.append(f"match_id: {report.get('match_id')}")
    lines.append(f"team_id: {report.get('team_id')}")
    lines.append(f"intelligence_id: {report.get('intelligence_id')}")
    lines.append(f"abstain: {report.get('abstain')}")
    lines.append(f"reason: {report.get('reason')}")
    lines.append(f"confidence: {report.get('confidence')}")
    lines.append("")
    lines.append("profile_summary:")
    lines.append(f"- {report.get('profile_summary')}")
    lines.append("")
    lines.append("strengths:")
    for x in report.get("strengths", []):
        lines.append(f"- {x}")
    lines.append("")
    lines.append("weaknesses:")
    for x in report.get("weaknesses", []):
        lines.append(f"- {x}")
    lines.append("")
    lines.append("risk_zones:")
    for x in report.get("risk_zones", []):
        lines.append(f"- {x}")
    lines.append("")
    lines.append("opponent_exploitation_paths:")
    for x in report.get("opponent_exploitation_paths", []):
        lines.append(f"- {x}")
    lines.append("")
    lines.append("recommended_actions:")
    for x in report.get("recommended_actions", []):
        verb = x.get("verb", "")
        target = x.get("target", "")
        condition = x.get("condition", "")
        invalidators = ", ".join(x.get("invalidators", []))
        lines.append(f"- {verb} {target} | when: {condition} | invalidators: {invalidators}")
    lines.append("")
    lines.append("counter_scenarios:")
    for x in report.get("counter_scenarios", []):
        lines.append(f"- {x}")
    lines.append("")
    lines.append("supporting_claim_ids:")
    for x in report.get("supporting_claim_ids", []):
        lines.append(f"- {x}")
    lines.append("")
    lines.append("supporting_metric_ids:")
    for x in report.get("supporting_metric_ids", []):
        lines.append(f"- {x}")
    lines.append("")
    lines.append("supporting_pattern_ids:")
    for x in report.get("supporting_pattern_ids", []):
        lines.append(f"- {x}")
    lines.append("")
    lines.append("watchlist:")
    for x in report.get("watchlist", []):
        lines.append(f"- {x}")
    lines.append("")
    return "\n".join(lines).strip() + "\n"

def main():
    parser = argparse.ArgumentParser(description="HPFA Intelligence Engine v0.1")
    parser.add_argument("--claims", required=True, help="claims.jsonl path")
    parser.add_argument("--claim-summary", required=True, help="claim_summary.json path")
    parser.add_argument("--validation-report", required=True, help="validation report path (.json/.txt/.log)")
    parser.add_argument("--metrics", default="", help="team_metrics.json or match_metrics.json path")
    parser.add_argument("--patterns", default="", help="patterns.jsonl path")
    parser.add_argument("--structures", default="", help="structures.jsonl path")
    parser.add_argument("--output-dir", required=True, help="output directory")
    parser.add_argument("--match-id", default="", help="explicit match_id override")
    parser.add_argument("--team-id", default="", help="explicit team_id override")
    args = parser.parse_args()

    os.makedirs(args.output_dir, exist_ok=True)

    validation = parse_validation_report(args.validation_report)
    validation_ok, validation_reason = validation_is_acceptable(validation)

    claims = read_jsonl(args.claims)
    claim_summary = read_json(args.claim_summary)

    patterns = load_optional_json_or_jsonl(args.patterns) or []
    structures = load_optional_json_or_jsonl(args.structures) or []
    metrics_data = load_optional_json_or_jsonl(args.metrics) or {}

    patterns_idx = build_index(patterns if isinstance(patterns, list) else [], ["pattern_id", "id"])
    structures_idx = build_index(structures if isinstance(structures, list) else [], ["structure_id", "id"])

    metric_records = []
    if isinstance(metrics_data, list):
        metric_records = metrics_data
    elif isinstance(metrics_data, dict):
        # dict ise metrikler tek obje veya metrics listesi olabilir
        if "metrics" in metrics_data and isinstance(metrics_data["metrics"], list):
            metric_records = metrics_data["metrics"]
        else:
            metric_records = [metrics_data]
    metrics_idx = build_index(metric_records, ["metric_id", "id", "name"])

    match_id = args.match_id or first_non_empty(claim_summary, ["match_id"], None)
    if not match_id and claims:
        match_id = first_non_empty(claims[0], ["match_id"], "unknown_match")
    match_id = match_id or "unknown_match"

    team_id = args.team_id or first_non_empty(claim_summary, ["team_id"], None)
    if not team_id and claims:
        team_id = first_non_empty(claims[0], ["team_id"], "unknown_team")
    team_id = team_id or "unknown_team"

    report = {
        "match_id": match_id,
        "team_id": team_id,
        "intelligence_id": f"intelligence_{uuid.uuid4().hex[:12]}",
        "profile_summary": "",
        "strengths": [],
        "weaknesses": [],
        "risk_zones": [],
        "opponent_exploitation_paths": [],
        "recommended_actions": [],
        "confidence": "low",
        "supporting_claim_ids": [],
        "supporting_metric_ids": [],
        "supporting_pattern_ids": [],
        "counter_scenarios": [],
        "abstain": True,
        "reason": "",
        "watchlist": []
    }

    if not validation_ok:
        report["abstain"] = True
        report["reason"] = f"insufficient_grounded_intelligence:{validation_reason}"
        json_out = os.path.join(args.output_dir, "intelligence_report_v0_1.json")
        txt_out = os.path.join(args.output_dir, "tactical_recommendation_report_v0_1.txt")
        safe_write_json(json_out, report)
        safe_write_text(txt_out, build_text_report(report))
        return 0

    claim_total = len(claims)
    if claim_total == 0:
        report["abstain"] = True
        report["reason"] = "insufficient_grounded_intelligence:claim_total_zero"
        json_out = os.path.join(args.output_dir, "intelligence_report_v0_1.json")
        txt_out = os.path.join(args.output_dir, "tactical_recommendation_report_v0_1.txt")
        safe_write_json(json_out, report)
        safe_write_text(txt_out, build_text_report(report))
        return 0

    grounded_claims = []
    abstained_claims = []
    domains_counter = Counter()
    support_density_accum = 0

    for claim in claims:
        status = normalize_status(first_non_empty(claim, ["claim_status", "status"], "PASS"))
        if status == "ABSTAIN":
            abstained_claims.append(claim)
            continue

        resolved = resolve_supporting_ids(claim, patterns_idx, metrics_idx, structures_idx)
        if not resolved["grounded"]:
            continue

        domain = classify_claim_domain(claim)
        domains_counter[domain] += 1
        support_density_accum += (
            resolved["resolved_patterns_count"] +
            resolved["resolved_metrics_count"] +
            resolved["resolved_structures_count"]
        )

        label = str(first_non_empty(claim, ["claim_label", "label", "claim_name", "name"], "")).strip()
        if not label:
            label = str(first_non_empty(claim, ["claim_type", "type"], "unlabeled_claim")).strip()

        grounded_claims.append({
            "raw": claim,
            "claim_id": resolved["claim_id"],
            "domain": domain,
            "label": label,
            "supporting_pattern_ids": resolved["supporting_pattern_ids"],
            "supporting_metric_ids": resolved["supporting_metric_ids"],
            "supporting_structure_ids": resolved["supporting_structure_ids"],
            "resolved_patterns_count": resolved["resolved_patterns_count"],
            "resolved_metrics_count": resolved["resolved_metrics_count"],
            "resolved_structures_count": resolved["resolved_structures_count"]
        })

    if len(grounded_claims) == 0:
        report["abstain"] = True
        report["reason"] = "insufficient_grounded_intelligence:no_grounded_claim"
        json_out = os.path.join(args.output_dir, "intelligence_report_v0_1.json")
        txt_out = os.path.join(args.output_dir, "tactical_recommendation_report_v0_1.txt")
        safe_write_json(json_out, report)
        safe_write_text(txt_out, build_text_report(report))
        return 0

    conflicts = detect_conflicts([g["raw"] for g in grounded_claims])
    if conflicts:
        report["abstain"] = True
        report["reason"] = "insufficient_grounded_intelligence:strong_conflict"
        report["watchlist"].append(f"conflicts={conflicts}")
        json_out = os.path.join(args.output_dir, "intelligence_report_v0_1.json")
        txt_out = os.path.join(args.output_dir, "tactical_recommendation_report_v0_1.txt")
        safe_write_json(json_out, report)
        safe_write_text(txt_out, build_text_report(report))
        return 0

    profile_summary = summarize_profile(domains_counter)
    support_density = support_density_accum / max(len(grounded_claims), 1)
    confidence = compute_confidence(len(grounded_claims), support_density)

    strengths = []
    weaknesses = []
    risk_zones = []
    opponent_paths = []
    recommended_actions = []
    counter_scenarios = []

    supporting_claim_ids = []
    supporting_metric_ids = set()
    supporting_pattern_ids = set()

    for g in grounded_claims:
        label_lc = g["label"].lower()
        domain = g["domain"]

        supporting_claim_ids.append(g["claim_id"])
        supporting_metric_ids.update(g["supporting_metric_ids"])
        supporting_pattern_ids.update(g["supporting_pattern_ids"])

        if domain == "transition":
            strengths.append("top kazanımı sonrası dikey tehdit üretme sinyali")
            weaknesses.append("yerleşik oyunda aynı verim sürekliliği belirsiz olabilir")
            risk_zones.append("orta saha top kaybı sonrası savunma yerleşimi")
            opponent_paths.append("ilk top kaybı anında merkezi geçiş hattını hızlandırma")
            counter_scenarios.append("rakip ilk pası geciktirilirse geçiş tehdidi düşebilir")
        elif domain == "pressing":
            strengths.append("baskı fazlarında top yönlendirme potansiyeli")
            weaknesses.append("ilk baskı hattı aşıldığında rest-defense gerilimi oluşabilir")
            risk_zones.append("ilk baskı hattı arkası merkez koridor")
            opponent_paths.append("baskıyı geniş alana çekip ikinci hatta erişim arama")
            counter_scenarios.append("baskı şiddeti oyunun ilerleyen bölümünde düşerse öneri değeri azalabilir")
        elif domain == "build_up":
            strengths.append("yerleşik kurulum sabrı veya bağlantı üretme sinyali")
            weaknesses.append("merkez bağlantı kesilirse çıkış akıcılığı düşebilir")
            risk_zones.append("ilk iki hat arası merkez bağlantı koridoru")
            opponent_paths.append("ilk pas yönünü kenara zorlayıp ikinci top alanını hedefleme")
            counter_scenarios.append("rakip merkezden kolay çıkamazsa kenar zorlama değeri düşebilir")
        elif domain == "progression":
            strengths.append("ileri taşıma veya hat kırma eğilimi")
            weaknesses.append("yarı alan erişimi engellenirse tempo daralabilir")
            risk_zones.append("zone14 ve halfspace girişleri")
            opponent_paths.append("yarı alan taşıyıcıyı destekten koparma")
            counter_scenarios.append("taşıyıcı destek yoğunluğu artarsa izole etme etkisi azalabilir")
        elif domain == "direct_play":
            strengths.append("doğrudan oyunla hızlı saha kat etme sinyali")
            weaknesses.append("ikinci toplar kaybedilirse sürdürülebilirlik düşebilir")
            risk_zones.append("ikinci top iniş bölgeleri")
            opponent_paths.append("uzun çıkışların iniş bölgesini aşırı yükleme")
            counter_scenarios.append("ilk ve ikinci top kontrolü aynı anda sağlanamazsa baskı boşa düşebilir")
        else:
            strengths.append("parçalı ama yönlü taktik sinyal")
            weaknesses.append("claim yoğunluğu sınırlı olduğu için profil kısmi")
            risk_zones.append("bağlamı tam kapanmayan geçiş anları")
            opponent_paths.append("erken tempo kırma ve merkez daraltma")
            counter_scenarios.append("kanıt yoğunluğu arttığında mevcut okuma revize edilebilir")

        for action in action_from_domain(domain):
            action = sanitize_action(action)
            if action:
                recommended_actions.append(action)

        if "fragile" in label_lc or "weak" in label_lc:
            weaknesses.append(f"{g['label']} temelli kırılganlık sinyali")
        if "strong" in label_lc or "effective" in label_lc:
            strengths.append(f"{g['label']} temelli kuvvet sinyali")

    # tekrarları azalt
    def unique_keep_order(items):
        seen = set()
        out = []
        for item in items:
            key = json.dumps(item, ensure_ascii=False, sort_keys=True) if isinstance(item, dict) else str(item)
            if key not in seen and str(item).strip():
                seen.add(key)
                out.append(item)
        return out

    strengths = unique_keep_order(strengths)[:5]
    weaknesses = unique_keep_order(weaknesses)[:5]
    risk_zones = unique_keep_order(risk_zones)[:5]
    opponent_paths = unique_keep_order(opponent_paths)[:5]
    recommended_actions = unique_keep_order(recommended_actions)[:6]
    counter_scenarios = unique_keep_order(counter_scenarios)[:5]
    supporting_claim_ids = unique_keep_order(supporting_claim_ids)
    supporting_metric_ids = unique_keep_order(sorted(supporting_metric_ids))
    supporting_pattern_ids = unique_keep_order(sorted(supporting_pattern_ids))

    if len(supporting_claim_ids) == 0:
        report["abstain"] = True
        report["reason"] = "insufficient_grounded_intelligence:no_supporting_claim_ids"
    else:
        report["abstain"] = False
        report["reason"] = validation_reason
        report["profile_summary"] = profile_summary
        report["strengths"] = strengths
        report["weaknesses"] = weaknesses
        report["risk_zones"] = risk_zones
        report["opponent_exploitation_paths"] = opponent_paths
        report["recommended_actions"] = recommended_actions
        report["confidence"] = confidence
        report["supporting_claim_ids"] = supporting_claim_ids
        report["supporting_metric_ids"] = supporting_metric_ids
        report["supporting_pattern_ids"] = supporting_pattern_ids
        report["counter_scenarios"] = counter_scenarios

        if normalize_status(validation.get("status")) == "WARN":
            report["watchlist"].append("validation_warn_accepted_under_stage_gate")
            report["watchlist"].extend(normalize_list(validation.get("warnings", [])))

    # güvenlik filtresi
    if has_forbidden_language(report.get("profile_summary", "")):
        report["abstain"] = True
        report["reason"] = "insufficient_grounded_intelligence:forbidden_language_profile"

    for item in report.get("recommended_actions", []):
        if has_forbidden_language(f"{item.get('verb','')} {item.get('target','')} {item.get('condition','')}"):
            report["abstain"] = True
            report["reason"] = "insufficient_grounded_intelligence:forbidden_language_action"
            break

    json_out = os.path.join(args.output_dir, "intelligence_report_v0_1.json")
    txt_out = os.path.join(args.output_dir, "tactical_recommendation_report_v0_1.txt")

    safe_write_json(json_out, report)
    safe_write_text(txt_out, build_text_report(report))
    return 0

if __name__ == "__main__":
    sys.exit(main())
