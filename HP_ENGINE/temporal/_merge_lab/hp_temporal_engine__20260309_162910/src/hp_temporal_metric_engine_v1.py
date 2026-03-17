import json
import sys
import time
from pathlib import Path

import numpy as np


if len(sys.argv) < 3:
    print("USAGE: hp_temporal_metric_engine_v1.py <mid> <temporal_signals_json> [out_json]")
    raise SystemExit(1)

MID = sys.argv[1]
SIG = sys.argv[2]
OUT = sys.argv[3] if len(sys.argv) >= 4 else f"tmp/rebuild_{MID}/temporal_metrics.v1.json"


def block(msg: str):
    print("BLOCK:", msg)
    raise SystemExit(2)


def load_json(path: str):
    p = Path(path)
    if not p.exists():
        block(f"missing_file={path}")
    try:
        with open(p, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception as e:
        block(f"json_load_error={path} err={e}")


def fnum(x):
    if x is None:
        return None
    try:
        return float(x)
    except Exception:
        try:
            s = str(x).strip()
            return float(s) if s != "" else None
        except Exception:
            return None


def clamp01(x: float) -> float:
    if x < 0:
        return 0.0
    if x > 1:
        return 1.0
    return x


def as_float_array(x):
    if not isinstance(x, list):
        return np.array([], dtype=float)
    vals = []
    for v in x:
        fv = fnum(v)
        vals.append(float(fv) if fv is not None else 0.0)
    return np.asarray(vals, dtype=float)


def safe_rate_per_min(total_count: float, n_bins: int, bin_size_sec: float) -> float:
    duration_min = (n_bins * bin_size_sec) / 60.0
    if duration_min <= 0:
        return 0.0
    return float(total_count / duration_min)


def compute_fft_metrics(signal_arr: np.ndarray, bin_size_sec: float):
    n = len(signal_arr)
    if n < 4:
        return {
            "tempo_peak_frequency_hz": 0.0,
            "tempo_peak_period_sec": 0.0,
            "tempo_spectral_entropy": 0.0,
            "tempo_total_power": 0.0,
        }

    x = signal_arr.astype(float)
    x = x - np.mean(x)

    if np.allclose(x, 0.0):
        return {
            "tempo_peak_frequency_hz": 0.0,
            "tempo_peak_period_sec": 0.0,
            "tempo_spectral_entropy": 0.0,
            "tempo_total_power": 0.0,
        }

    X = np.fft.rfft(x)
    psd = np.abs(X) ** 2
    freqs = np.fft.rfftfreq(n, d=bin_size_sec)

    if len(freqs) <= 1:
        return {
            "tempo_peak_frequency_hz": 0.0,
            "tempo_peak_period_sec": 0.0,
            "tempo_spectral_entropy": 0.0,
            "tempo_total_power": float(np.sum(psd)),
        }

    # DC hariç
    freqs_nz = freqs[1:]
    psd_nz = psd[1:]

    total_power = float(np.sum(psd_nz))
    if total_power <= 0:
        return {
            "tempo_peak_frequency_hz": 0.0,
            "tempo_peak_period_sec": 0.0,
            "tempo_spectral_entropy": 0.0,
            "tempo_total_power": 0.0,
        }

    idx = int(np.argmax(psd_nz))
    peak_freq = float(freqs_nz[idx])
    peak_period = float(1.0 / peak_freq) if peak_freq > 0 else 0.0

    p = psd_nz / (total_power + 1e-12)
    spectral_entropy = float(-np.sum(p * np.log2(p + 1e-12)))

    return {
        "tempo_peak_frequency_hz": round(peak_freq, 6),
        "tempo_peak_period_sec": round(peak_period, 6),
        "tempo_spectral_entropy": round(spectral_entropy, 6),
        "tempo_total_power": round(total_power, 6),
    }


def compute_attack_cluster_index(attack_arr: np.ndarray, bin_size_sec: float):
    idx = np.where(attack_arr > 0)[0]
    if len(idx) < 3:
        return 0.0

    event_times = idx.astype(float) * bin_size_sec
    iei = np.diff(event_times)
    if len(iei) == 0:
        return 0.0

    mean_iei = float(np.mean(iei))
    std_iei = float(np.std(iei, ddof=0))
    if mean_iei <= 0:
        return 0.0

    return round(std_iei / mean_iei, 6)


def rolling_peak_periods(signal_arr: np.ndarray, bin_size_sec: float, n_windows: int = 4):
    n = len(signal_arr)
    if n < 16:
        return []

    window_len = n // n_windows
    if window_len < 8:
        return []

    periods = []
    for i in range(n_windows):
        start = i * window_len
        end = (i + 1) * window_len if i < n_windows - 1 else n
        seg = signal_arr[start:end]
        res = compute_fft_metrics(seg, bin_size_sec)
        p = fnum(res.get("tempo_peak_period_sec"))
        if p is not None and p > 0:
            periods.append(float(p))
    return periods


def compute_rhythm_stability_index(signal_arr: np.ndarray, bin_size_sec: float):
    periods = rolling_peak_periods(signal_arr, bin_size_sec, n_windows=4)
    if len(periods) < 2:
        return 0.0, periods

    arr = np.asarray(periods, dtype=float)
    mean_p = float(np.mean(arr))
    std_p = float(np.std(arr, ddof=0))
    if mean_p <= 0:
        return 0.0, periods

    score = 1.0 - (std_p / (mean_p + 1e-12))
    return round(clamp01(score), 6), periods


def moving_average(arr: np.ndarray, k: int = 5):
    if len(arr) == 0:
        return arr
    k = max(1, int(k))
    kernel = np.ones(k, dtype=float) / float(k)
    return np.convolve(arr, kernel, mode="same")


def compute_phase_transition_rate(attack_arr: np.ndarray, press_arr: np.ndarray, bin_size_sec: float):
    if len(attack_arr) == 0 or len(press_arr) == 0:
        return 0.0, {"attack_dominant_bins": 0, "press_dominant_bins": 0, "neutral_bins": 0}

    a = moving_average(attack_arr.astype(float), 5)
    p = moving_average(press_arr.astype(float), 5)

    # 1 = attack dominant, -1 = press dominant, 0 = neutral
    states = []
    for av, pv in zip(a, p):
        diff = av - pv
        if diff > 0.10:
            states.append(1)
        elif diff < -0.10:
            states.append(-1)
        else:
            states.append(0)

    transitions = 0
    prev = states[0]
    for cur in states[1:]:
        if cur != prev:
            transitions += 1
        prev = cur

    live_bins = int(np.sum((attack_arr + press_arr) > 0))
    live_minutes = (live_bins * bin_size_sec) / 60.0
    rate = float(transitions / live_minutes) if live_minutes > 0 else 0.0

    summary = {
        "attack_dominant_bins": int(sum(1 for x in states if x == 1)),
        "press_dominant_bins": int(sum(1 for x in states if x == -1)),
        "neutral_bins": int(sum(1 for x in states if x == 0)),
    }
    return round(rate, 6), summary


def compute_signal_state_entropy(event_arr: np.ndarray, attack_arr: np.ndarray, press_arr: np.ndarray):
    if len(event_arr) == 0:
        return 0.0

    states = []
    for e, a, p in zip(event_arr, attack_arr, press_arr):
        if e <= 0:
            states.append("idle")
        elif a > 0 and p <= 0:
            states.append("attack")
        elif p > 0 and a <= 0:
            states.append("press")
        elif a > 0 and p > 0:
            states.append("contested")
        else:
            states.append("circulation")

    counts = {}
    for s in states:
        counts[s] = counts.get(s, 0) + 1

    total = float(len(states))
    probs = np.asarray([c / total for c in counts.values()], dtype=float)
    entropy = float(-np.sum(probs * np.log2(probs + 1e-12)))
    return round(entropy, 6), counts


def main():
    sigd = load_json(SIG)
    signals = sigd.get("signals") or {}
    summary = sigd.get("summary") or {}

    event_arr = as_float_array(signals.get("event_density_signal"))
    attack_arr = as_float_array(signals.get("attack_burst_signal"))
    press_arr = as_float_array(signals.get("turnover_pressure_proxy_signal"))

    if len(event_arr) == 0:
        block("event_density_signal_empty")
    if not (len(event_arr) == len(attack_arr) == len(press_arr)):
        block("signal_length_mismatch")

    bin_size_sec = fnum(summary.get("signal_bin_size_sec")) or 1.0
    n_bins = len(event_arr)

    fft_metrics = compute_fft_metrics(event_arr, bin_size_sec)
    attack_cluster_index = compute_attack_cluster_index(attack_arr, bin_size_sec)
    rhythm_stability_index, rolling_periods = compute_rhythm_stability_index(event_arr, bin_size_sec)
    phase_transition_rate, phase_summary = compute_phase_transition_rate(attack_arr, press_arr, bin_size_sec)
    temporal_entropy, temporal_state_counts = compute_signal_state_entropy(event_arr, attack_arr, press_arr)

    metrics = {
        "EVENT_RATE_PER_MIN": round(safe_rate_per_min(float(np.sum(event_arr)), n_bins, bin_size_sec), 6),
        "ATTACK_RATE_PER_MIN": round(safe_rate_per_min(float(np.sum(attack_arr)), n_bins, bin_size_sec), 6),
        "TURNOVER_PRESSURE_RATE_PER_MIN": round(safe_rate_per_min(float(np.sum(press_arr)), n_bins, bin_size_sec), 6),
        "TEMPO_PEAK_FREQUENCY_HZ": fft_metrics["tempo_peak_frequency_hz"],
        "TEMPO_PEAK_PERIOD_SEC": fft_metrics["tempo_peak_period_sec"],
        "TEMPO_SPECTRAL_ENTROPY": fft_metrics["tempo_spectral_entropy"],
        "ATTACK_CLUSTER_INDEX": attack_cluster_index,
        "RHYTHM_STABILITY_INDEX": rhythm_stability_index,
        "PHASE_TRANSITION_RATE": phase_transition_rate,
        "TEMPORAL_STATE_ENTROPY": temporal_entropy,
    }

    out = {
        "schema": "HPFA_TEMPORAL_METRICS_V1",
        "mid": MID,
        "created_at_unix": int(time.time()),
        "inputs": {
            "temporal_signals": SIG,
        },
        "summary": {
            "signal_bin_size_sec": bin_size_sec,
            "signal_n_bins": n_bins,
            "events_total_from_signal": int(np.sum(event_arr)),
            "attack_total_from_signal": int(np.sum(attack_arr)),
            "turnover_pressure_total_from_signal": int(np.sum(press_arr)),
            "rolling_peak_periods_sec": [round(x, 6) for x in rolling_periods],
            "phase_state_summary": phase_summary,
            "temporal_state_counts": temporal_state_counts,
        },
        "metrics": metrics,
    }

    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)

    print("OUT=" + OUT)
    print("MID=" + MID)
    for k in [
        "EVENT_RATE_PER_MIN",
        "ATTACK_RATE_PER_MIN",
        "TURNOVER_PRESSURE_RATE_PER_MIN",
        "TEMPO_PEAK_FREQUENCY_HZ",
        "TEMPO_PEAK_PERIOD_SEC",
        "TEMPO_SPECTRAL_ENTROPY",
        "ATTACK_CLUSTER_INDEX",
        "RHYTHM_STABILITY_INDEX",
        "PHASE_TRANSITION_RATE",
        "TEMPORAL_STATE_ENTROPY",
    ]:
        print(f"METRIC::{k}={metrics.get(k)}")


if __name__ == "__main__":
    main()
