"""TraceJudge scoring: per-response components, round-level consistency, duplicate handling, reward curve.

Component weights follow the Checkpoint-1 draft (0.60 calibrated correctness, 0.20 evidence, 0.10 perturbation
consistency, 0.10 format+latency). Correctness = 1 - Brier/2 (strictly proper: honest calibrated reports maximise
expected score).
"""
from __future__ import annotations

import json
from collections import defaultdict

import numpy as np

from . import LABELS
from .perturb import canonical_evidence
from .trajectories import LABEL_MIX

K = len(LABELS)
WEIGHTS = {"correct": 0.60, "evidence": 0.20, "consistency": 0.10, "format": 0.10}
TIMEOUT_MS = 12_000.0
DUP_MODES = ("none", "zero_exact", "split_canonical", "earliest_canonical")


def valid(resp) -> bool:
    try:
        p = np.asarray(resp["probs"], float)
        return (p.shape == (K,) and np.all(p >= 0) and abs(p.sum() - 1) < 1e-3
                and all(isinstance(i, int) for i in resp["evidence"]) and resp["latency_ms"] >= 0)
    except Exception:
        return False


def brier(p, y: int) -> float:
    return float(((np.asarray(p, float) - np.eye(K)[y]) ** 2).sum())


def evidence_score(ev_canon: list[int], truth_ev: list[int], y: int) -> float:
    if y == 0:
        return 1.0 if not ev_canon else max(0.0, 1.0 - 0.25 * len(ev_canon))
    a, b = set(ev_canon), set(truth_ev)
    if not a or not b:
        return 0.0
    tp = len(a & b)
    return 0.0 if tp == 0 else 2 * tp / (len(a) + len(b))


def score_item(resp, y: int, truth_ev: list[int], perm: list[int]) -> dict:
    """Components for one response (consistency is filled in at round level)."""
    if not valid(resp) or resp["latency_ms"] > TIMEOUT_MS:
        return {"correct": 0.0, "evidence": 0.0, "format": 0.0, "valid": False, "brier": 2.0, "hit": 0}
    p = resp["probs"]
    return {"correct": 1 - brier(p, y) / 2, "evidence": evidence_score(canonical_evidence(resp["evidence"], perm), truth_ev, y),
            "format": 1.0, "valid": True, "brier": brier(p, y), "hit": int(int(np.argmax(p)) == y)}


def total(c: dict, consistency: float) -> float:
    if not c["valid"]:
        return 0.0
    return WEIGHTS["correct"] * c["correct"] + WEIGHTS["evidence"] * c["evidence"] + WEIGHTS["consistency"] * consistency + WEIGHTS["format"] * c["format"]


def consistency(p1, p2) -> float:
    return 1.0 - 0.5 * float(np.abs(np.asarray(p1) - np.asarray(p2)).sum())


def prior_reference_score(ys: list[int], truth_evs) -> float:
    """Expected round score of the trivial 'report the class prior, cite nothing' answer on this batch."""
    out = []
    for y, ev in zip(ys, truth_evs):
        c = {"correct": 1 - brier(LABEL_MIX, y) / 2, "evidence": evidence_score([], ev, y), "format": 1.0, "valid": True}
        out.append(total(c, 1.0))
    return float(np.mean(out))


# ------------------------------------------------------------------ duplicates
def _exact_sig(resp):
    return json.dumps([round(x, 6) for x in resp["probs"]] + sorted(resp["evidence"]))


def dedupe(round_scores: dict[int, float], responses: dict[int, dict[str, dict]], canon: dict[int, dict[str, tuple]],
           mode: str, tol: float = 0.02, link_rate: float = 0.8) -> tuple[dict[int, float], list[list[int]]]:
    """Apply a duplicate rule to per-miner round scores.

    responses[uid][item] = raw response (on whatever variant that miner received)
    canon[uid][item]     = (probs, canonical evidence tuple, latency) mapped back to the canonical trajectory
    zero_exact:          draft rule - byte-identical responses to the same query score 0 for *all* copies
    split_canonical:     miners whose canonical answers agree on >= link_rate of items form a cluster; the
                         cluster's best score is split evenly among members
    earliest_canonical:  same clusters; the member with the lowest median latency keeps its score, others get 0
    """
    uids = sorted(round_scores)
    if mode == "none":
        return dict(round_scores), []
    if mode == "zero_exact":
        zero = set()
        items = set().union(*[set(responses[u]) for u in uids]) if uids else set()
        for it in items:
            groups = defaultdict(list)
            for u in uids:
                if it in responses[u]:
                    groups[_exact_sig(responses[u][it])].append(u)
            for g in groups.values():
                if len(g) > 1:
                    zero.update(g)
        clusters = [[u] for u in sorted(zero)]
        return {u: (0.0 if u in zero else s) for u, s in round_scores.items()}, clusters
    parent = {u: u for u in uids}

    def find(u):
        while parent[u] != u:
            parent[u] = parent[parent[u]]; u = parent[u]
        return u
    for i, a in enumerate(uids):
        for b in uids[i + 1:]:
            common = set(canon[a]) & set(canon[b])
            if not common:
                continue
            agree = sum(1 for it in common if np.max(np.abs(np.asarray(canon[a][it][0]) - np.asarray(canon[b][it][0]))) <= tol
                        and canon[a][it][1] == canon[b][it][1])
            if agree / len(common) >= link_rate:
                parent[find(a)] = find(b)
    groups = defaultdict(list)
    for u in uids:
        groups[find(u)].append(u)
    out = dict(round_scores)
    clusters = [sorted(g) for g in groups.values() if len(g) > 1]
    for g in clusters:
        if mode == "split_canonical":
            best = max(round_scores[u] for u in g)
            for u in g:
                out[u] = best / len(g)
        elif mode == "earliest_canonical":
            lat = {u: float(np.median([canon[u][it][2] for it in canon[u]])) for u in g}
            win = min(g, key=lambda u: lat[u])
            for u in g:
                out[u] = round_scores[u] if u == win else 0.0
        else:
            raise ValueError(mode)
    return out, clusters


# ------------------------------------------------------------------ reward curve
def weights_from_scores(ema: dict[int, float], ref: float, curve: str = "excess_sq") -> dict[int, float]:
    """linear:     w ~ score (draft-naive)
    excess_sq:  w ~ max(0, score - prior_reference)^2  (v1: trivial strategies earn exactly 0, convex at the top)"""
    if curve == "linear":
        w = {u: max(0.0, s) for u, s in ema.items()}
    elif curve == "excess_sq":
        w = {u: max(0.0, s - ref) ** 2 for u, s in ema.items()}
    else:
        raise ValueError(curve)
    z = sum(w.values())
    return {u: (v / z if z > 0 else 0.0) for u, v in w.items()}
