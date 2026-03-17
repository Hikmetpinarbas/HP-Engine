#!/usr/bin/env python3
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
CANON = ROOT / "HP_ENGINE" / "pattern" / "_bind_ready" / "hp_pattern_engine.py"

def main():
    argv = sys.argv[1:]
    if not argv or argv[0] in ("-h", "--help"):
        print("USAGE: hp_pattern_engine_v2.py <mid> <sequence_json> <graph_json> <out_json>")
        raise SystemExit(0)

    if len(argv) < 4:
        print("USAGE: hp_pattern_engine_v2.py <mid> <sequence_json> <graph_json> <out_json>")
        raise SystemExit(1)

    cmd = [sys.executable, str(CANON), *argv]
    raise SystemExit(subprocess.call(cmd))

if __name__ == "__main__":
    main()
