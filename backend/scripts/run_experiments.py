"""Run every experiment and write results/*.json (all SIMULATED). Usage: run_experiments.py [--quick] [--only a,b]"""
import argparse
import json
import platform
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tracejudge import __version__, experiments as X  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "results"
ALL = ["dataset", "miner_quality", "field", "copying", "sybil", "twins", "memorization", "weight_copying", "collusion", "proper_scoring", "localnet_trace"]


def _np(o):
    if isinstance(o, (np.floating,)):
        return float(o)
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, np.ndarray):
        return o.tolist()
    raise TypeError(type(o))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--only", default="")
    a = ap.parse_args()
    X.QUICK["on"] = a.quick
    out = OUT if not a.quick else ROOT / "runs" / "quick"
    out.mkdir(parents=True, exist_ok=True)
    names = a.only.split(",") if a.only else ALL
    timing = {}
    for n in names:
        t = time.time()
        res = getattr(X, n)()
        timing[n] = round(time.time() - t, 1)
        (out / f"{n}.json").write_text(json.dumps(res, default=_np, indent=1))
        print(f"{n}: {timing[n]}s", flush=True)
    meta_p = out / "meta.json"
    meta = json.loads(meta_p.read_text()) if meta_p.exists() else {}
    meta.update({"version": __version__, "generated_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                 "python": platform.python_version(), "numpy": np.__version__, "quick": a.quick,
                 "timing_s": {**meta.get("timing_s", {}), **timing},
                 "label": "SIMULATED: synthetic trajectories + local pure-python chain; no testnet, no TAO, no wallets, no LLM/API calls"})
    meta_p.write_text(json.dumps(meta, indent=1))


if __name__ == "__main__":
    main()
