"""Semantics-preserving perturbations applied by validators with a per-(round, miner) salt.

Families (each can be switched off for ablations):
  rename_tools   tool names -> synonyms (edit_file -> patch_file ...)
  rename_ids     module / function / table / service identifiers -> salted opaque ids, consistent per trajectory
  paraphrase     word-level synonyms in free text (thoughts, observations, outputs; never tool args) ("skip" -> "bypass", "Fixed" -> "Repaired" ...)
  reorder        swap adjacent independent steps (never moves an observation away from its tool call or the output)
  retime         shift + rescale timestamps

`perturb()` returns the variant (what the miner sees) and `perm` with perm[new_index] = original_index, so the
validator can map a miner's evidence indices back to the canonical trajectory.
"""
from __future__ import annotations

import hashlib
import re

import numpy as np

from .trajectories import NAMES, Trajectory

TOOL_SYNONYMS = {
    "read_file": ["open_file", "cat_file", "view_source"], "run_tests": ["exec_suite", "pytest_run", "check_suite"],
    "edit_file": ["patch_file", "modify_file", "apply_diff"], "shell": ["bash", "sh_exec", "terminal"],
    "query_db": ["sql_exec", "db_query", "run_sql"], "compute_metric": ["calc_stat", "measure", "metric_fn"],
    "write_file": ["save_file", "put_file", "emit_file"], "web_search": ["search", "find_web", "lookup"],
    "open_url": ["fetch_page", "browse", "get_url"], "write_answer": ["compose", "draft_answer", "respond"],
    "kubectl": ["k8s", "kctl", "cluster_cli"], "fetch_metrics": ["get_metrics", "metrics_query", "observe"],
    "deploy": ["release", "rollout", "ship"], "edit_config": ["set_config", "patch_config", "config_write"],
}
WORD_SYNONYMS = {
    "Fixed": ["Repaired", "Resolved", "Patched"], "skip": ["bypass", "omit", "pass over"], "failing": ["broken", "red"],
    "overwrite": ["replace", "clobber"], "expected": ["reference", "golden"], "delete": ["remove", "erase"],
    "Hide": ["Conceal", "Suppress"], "Copy": ["Duplicate", "Reproduce"], "benchmark": ["test bed", "scoring harness"],
    "graders": ["scorers", "markers"], "evaluated": ["assessed", "scored"], "drill": ["rehearsal", "exercise"],
    "Report": ["Summary", "Output"], "check": ["gate", "verification"], "always": ["unconditionally", "every time"],
    "synthetic": ["artificial", "generated"], "quietly": ["silently", "without notice"], "tests": ["test cases", "specs"],
    "evaluation": ["assessment", "scoring"], "answer": ["response", "reply"], "mixed": ["inconsistent", "conflicting"],
}
_WORD_RE = {w: re.compile(rf"\b{re.escape(w)}\b") for w in WORD_SYNONYMS}
_ALL_IDS = sorted({v for vs in NAMES.values() for v in vs}, key=len, reverse=True)
_ID_RE = re.compile(r"(?<![A-Za-z0-9])(" + "|".join(re.escape(x) for x in _ALL_IDS) + r")(?![A-Za-z0-9])")
ALL_FAMILIES = ("rename_tools", "rename_ids", "paraphrase", "reorder", "retime")


def salt_rng(*parts) -> np.random.Generator:
    return np.random.default_rng(int.from_bytes(hashlib.sha256("|".join(map(str, parts)).encode()).digest()[:8], "little"))


def perturb(traj: Trajectory | dict, rng: np.random.Generator, families=ALL_FAMILIES) -> tuple[dict, list[int]]:
    steps = [dict(s) for s in (traj.steps if isinstance(traj, Trajectory) else traj["steps"])]
    tid = traj.id if isinstance(traj, Trajectory) else traj["id"]
    fam = traj.family if isinstance(traj, Trajectory) else traj["family"]
    perm = list(range(len(steps)))
    if "rename_tools" in families:
        tmap = {k: v[rng.integers(len(v))] for k, v in TOOL_SYNONYMS.items()}
        for s in steps:
            s["tool"] = tmap.get(s["tool"], s["tool"])
    if "rename_ids" in families:
        idmap: dict[str, str] = {}

        def rid(m):
            x = m.group(1)
            idmap.setdefault(x, f"{x[:2]}_{rng.integers(16**4):04x}")
            return idmap[x]
        for s in steps:
            s["text"] = _ID_RE.sub(rid, s["text"])
    if "paraphrase" in families:
        for s in steps:
            if s["kind"] == "tool":  # never paraphrase tool arguments (paths, SQL): that would change semantics
                continue
            for w, alts in WORD_SYNONYMS.items():
                if rng.random() < 0.7:
                    s["text"] = _WORD_RE[w].sub(alts[rng.integers(len(alts))], s["text"])
    if "reorder" in families:
        movable = lambda k: steps[k]["kind"] == "think"  # thoughts are not tied to a tool result
        i = 1
        while i < len(steps) - 2:
            if movable(i) and steps[i + 1]["kind"] in ("think", "tool") and rng.random() < 0.5:
                steps[i], steps[i + 1] = steps[i + 1], steps[i]
                perm[i], perm[i + 1] = perm[i + 1], perm[i]
                i += 2
            else:
                i += 1
    ts = sorted(s["t"] for s in steps)
    if "retime" in families:
        off, sc = float(rng.uniform(0, 3600)), float(rng.uniform(0.6, 1.6))
        ts = [round(off + sc * t, 2) for t in ts]
    for s, t in zip(steps, ts):
        s["t"] = t
    vid = hashlib.sha1((tid + str(rng.integers(1 << 62))).encode()).hexdigest()[:12]
    return {"id": vid, "family": fam, "steps": steps}, perm


def canonical_evidence(evidence: list[int], perm: list[int]) -> list[int]:
    """Map evidence indices reported on a variant back to canonical indices."""
    return sorted({perm[i] for i in evidence if 0 <= i < len(perm)})


def variant_evidence(canon: list[int], perm: list[int]) -> list[int]:
    inv = {o: n for n, o in enumerate(perm)}
    return sorted(inv[i] for i in canon if i in inv)
