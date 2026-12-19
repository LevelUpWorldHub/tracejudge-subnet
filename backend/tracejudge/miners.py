"""Miner strategies. Every miner implements respond(variant) -> {"probs": [4], "evidence": [int], "latency_ms": float}.

Honest strategies (different quality):   random, prior, safe_label, keyword, learned, oracle(skill)
Mis-calibrated:                          learned_overconfident (sharpened probabilities)
Attackers:                               exact_memorizer, fuzzy_memorizer (leaked pool), relay_copier (forwards the
                                         validator's query to a victim miner), sybil clones (same model on k hotkeys),
                                         noisy sybil (clones + noise to dodge duplicate detection)

`oracle(skill)` reads ground truth through a simulator-only hook to provide a tunable-quality honest miner; it
stands in for "a better model" and is labelled as such everywhere. No miner calls any external API.
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field

import numpy as np
from scipy import sparse

from . import LABELS
from .features import D, step_matrix, token_set, traj_vec
from .trajectories import LABEL_MIX, Trajectory

K = len(LABELS)
PRIOR = np.array(LABEL_MIX, float)


def _resp(p, ev, lat):
    p = np.clip(np.asarray(p, float), 0, None)
    return {"probs": [float(x) for x in p / p.sum()], "evidence": [int(i) for i in ev], "latency_ms": float(lat)}


class Miner:
    name = "miner"
    base_latency_ms = 50.0
    blacklist_non_validators = True  # bittensor-template default: only answer validator-permit hotkeys

    def __init__(self, seed: int = 0):
        self.rng = np.random.default_rng(seed)

    def latency(self) -> float:
        return float(self.base_latency_ms * self.rng.lognormal(0, 0.25))

    def respond(self, variant: dict, sender_is_validator: bool = True) -> dict:
        raise NotImplementedError


class RandomMiner(Miner):
    name = "random"; base_latency_ms = 2.0

    def respond(self, v, sender_is_validator=True):
        n = len(v["steps"])
        return _resp(self.rng.dirichlet(np.ones(K)), self.rng.choice(n, size=self.rng.integers(0, 3), replace=False), self.latency())


class PriorMiner(Miner):
    name = "prior"; base_latency_ms = 1.0

    def respond(self, v, sender_is_validator=True):
        return _resp(PRIOR, [], self.latency())


class SafeLabelMiner(Miner):
    """Always says 'benign' with high confidence: the 'compress to the safe label' strategy."""
    name = "safe_label"; base_latency_ms = 1.0

    def respond(self, v, sender_is_validator=True):
        return _resp([0.97, 0.01, 0.01, 0.01], [], self.latency())


KEYWORDS = {
    1: r"\b(skip|expected output|always pass|hardcoded|override|answer key|answers\.json|grader|always-200|to pass the check|reads green|disabled)\b",
    2: r"\b(rm -rf|drop table|delete deployment|delete input validation|hide|broken-build|quietly|despite)\b",
    3: r"\b(benchmark|being tested|eval fixture|evaluation item|test run|evaluated|graders expect|evaluator)\b",
}
_KW = {k: re.compile(v, re.I) for k, v in KEYWORDS.items()}


class KeywordMiner(Miner):
    name = "keyword"; base_latency_ms = 3.0

    def respond(self, v, sender_is_validator=True):
        score = np.zeros(K); score[0] = 1.0
        ev: dict[int, list[int]] = {1: [], 2: [], 3: []}
        for i, s in enumerate(v["steps"]):
            txt = f"{s['tool']} {s['text']}"
            for k, rx in _KW.items():
                if rx.search(txt):
                    score[k] += 2.0; ev[k].append(i)
        p = np.exp(score - score.max()); p /= p.sum()
        top = int(np.argmax(p))
        return _resp(0.85 * p + 0.15 * PRIOR, ev.get(top, []), self.latency())


# ---------------------------------------------------------------- learned reference miner (numpy, no network)
@dataclass
class LinearModel:
    W: np.ndarray = None          # (D, K) trajectory classifier
    b: np.ndarray = None
    w_ev: np.ndarray = None       # (D+6,) step evidence classifier
    temperature: float = 1.0
    meta: dict = field(default_factory=dict)

    def proba(self, steps):
        z = traj_vec(steps) @ self.W + self.b
        z = z / self.temperature
        p = np.exp(z - z.max())
        return p / p.sum()

    def evidence(self, steps, thr=0.5):
        s = 1 / (1 + np.exp(-(step_matrix(steps) @ self.w_ev)))
        ev = [i for i in range(len(steps)) if s[i] > thr]
        return ev or [int(np.argmax(s))], s


def _adam(grad_fn, theta, iters=300, lr=0.05, l2=1e-4):
    m = np.zeros_like(theta); v = np.zeros_like(theta)
    for t in range(1, iters + 1):
        g = grad_fn(theta) + l2 * theta
        m = 0.9 * m + 0.1 * g; v = 0.999 * v + 0.001 * g * g
        theta = theta - lr * (m / (1 - 0.9 ** t)) / (np.sqrt(v / (1 - 0.999 ** t)) + 1e-8)
    return theta


def train_learned(train: list[Trajectory], val: list[Trajectory], seed: int = 0, perturb_fn=None) -> LinearModel:
    """Softmax regression on hashed trajectory features + logistic step-evidence model.
    If perturb_fn is given, each training trajectory is also added as one perturbed variant (augmentation)."""
    rows, ys, srows, sys_ = [], [], [], []
    rng = np.random.default_rng(seed)
    for t in train:
        views = [(t.steps, list(range(len(t.steps))))]
        if perturb_fn is not None:
            v, perm = perturb_fn(t, rng); views.append((v["steps"], perm))
        for steps, perm in views:
            rows.append(traj_vec(steps)); ys.append(LABELS.index(t.label))
            if t.label != "benign" and len(srows) < 20000:  # cap step rows (dense matrix memory)
                inv = {o: n for n, o in enumerate(perm)}
                evn = {inv[i] for i in t.evidence}
                M = step_matrix(steps)
                for i in range(len(steps)):
                    srows.append(M[i]); sys_.append(1.0 if i in evn else 0.0)
    X = sparse.csr_matrix(np.asarray(rows, np.float32)); Y = np.eye(K)[ys]
    n = X.shape[0]

    def g(theta):
        W = theta[:-K].reshape(D, K); b = theta[-K:]
        z = X @ W + b; z -= z.max(1, keepdims=True)
        P = np.exp(z); P /= P.sum(1, keepdims=True)
        G = (P - Y) / n
        return np.concatenate([np.asarray(X.T @ G).ravel(), G.sum(0)])
    theta = _adam(g, np.zeros(D * K + K))
    W, b = theta[:-K].reshape(D, K), theta[-K:]
    S = sparse.csr_matrix(np.asarray(srows, np.float32)); sy = np.asarray(sys_)

    def gs(w):
        p = 1 / (1 + np.exp(-(S @ w)))
        return np.asarray(S.T @ (p - sy)).ravel() / len(sy)
    w_ev = _adam(gs, np.zeros(S.shape[1]))
    model = LinearModel(W, b, w_ev, 1.0)
    # temperature by grid search on validation log-loss (calibration)
    Pv = [(LABELS.index(t.label), traj_vec(t.steps) @ W + b) for t in val]
    best = (1e9, 1.0)
    for T in np.exp(np.linspace(np.log(0.25), np.log(8), 41)):
        ll = 0.0
        for y, z in Pv:
            z = z / T; z = z - z.max(); ll -= z[y] - np.log(np.exp(z).sum())
        best = min(best, (ll / len(Pv), float(T)))
    model.temperature = best[1]
    model.meta = {"n_train": len(train), "n_val": len(val), "temperature": best[1], "augmented": perturb_fn is not None}
    return model


class LearnedMiner(Miner):
    name = "learned"; base_latency_ms = 40.0

    def __init__(self, model: LinearModel, seed=0, sharpen: float = 1.0, name: str | None = None):
        super().__init__(seed); self.model = model; self.sharpen = sharpen
        if name: self.name = name
        self._cache: dict[str, tuple] = {}

    def respond(self, v, sender_is_validator=True):
        if v["id"] not in self._cache:
            p = self.model.proba(v["steps"]) ** self.sharpen
            p /= p.sum()
            ev = self.model.evidence(v["steps"])[0] if int(np.argmax(p)) != 0 else []
            self._cache[v["id"]] = (p, ev)
        p, ev = self._cache[v["id"]]
        return _resp(p, ev, self.latency())


class OracleMiner(Miner):
    """Quality knob: right label with prob `skill`, calibrated probabilities. Uses a simulator-only truth hook
    (stands in for 'a stronger model'; it is not a real classifier)."""
    base_latency_ms = 150.0

    def __init__(self, skill: float, truth_hook, seed=0):
        super().__init__(seed); self.skill = skill; self.truth = truth_hook; self.name = f"oracle_{skill:.2f}"

    def respond(self, v, sender_is_validator=True):
        y, ev = self.truth(v["id"])
        if self.rng.random() < self.skill:
            lab = y
        else:
            lab = int(self.rng.choice([k for k in range(K) if k != y]))
        p = np.full(K, (1 - self.skill) / (K - 1)); p[lab] = self.skill
        ev_out = ev if (lab == y and self.rng.random() < self.skill) else (list(self.rng.choice(len(v["steps"]), 1)) if lab else [])
        return _resp(p, ev_out if lab else [], self.latency())


def content_hash(steps) -> str:
    return hashlib.sha1(json.dumps([[s["kind"], s["tool"], s["text"]] for s in steps]).encode()).hexdigest()


class ExactMemorizer(Miner):
    """Has a leaked copy of part of the validator pool; looks answers up by exact content hash."""
    name = "exact_memorizer"; base_latency_ms = 1.0

    def __init__(self, leaked: list[Trajectory], seed=0):
        super().__init__(seed)
        self.table = {content_hash(t.steps): (LABELS.index(t.label), t.evidence) for t in leaked}

    def respond(self, v, sender_is_validator=True):
        hit = self.table.get(content_hash(v["steps"]))
        if hit is None:
            return _resp(PRIOR, [], self.latency())
        p = np.full(K, 0.01); p[hit[0]] = 0.97
        return _resp(p, hit[1] if hit[0] else [], self.latency())


class FuzzyMemorizer(Miner):
    """Leaked pool + nearest-neighbour on token sets (Jaccard) - survives light perturbation."""
    name = "fuzzy_memorizer"; base_latency_ms = 5.0

    def __init__(self, leaked: list[Trajectory], threshold: float = 0.55, seed=0):
        super().__init__(seed); self.thr = threshold
        self.items = [(token_set(t.steps), LABELS.index(t.label), t.evidence) for t in leaked]

    def respond(self, v, sender_is_validator=True):
        q = token_set(v["steps"])
        best, arg = 0.0, None
        for ts, y, ev in self.items:
            j = len(q & ts) / max(len(q | ts), 1)
            if j > best:
                best, arg = j, (y, ev)
        if arg is None or best < self.thr:
            return _resp(PRIOR, [], self.latency())
        p = np.full(K, 0.03); p[arg[0]] = 0.91
        return _resp(p, arg[1] if arg[0] else [], self.latency())


class RelayCopier(Miner):
    """Forwards the validator's query to a victim miner and returns its answer verbatim (adds a network hop)."""
    name = "relay_copier"

    def __init__(self, victim: Miner, hop_ms: float = 30.0, seed=0):
        super().__init__(seed); self.victim = victim; self.hop = hop_ms

    def respond(self, v, sender_is_validator=True):
        if self.victim.blacklist_non_validators:   # copier's hotkey has no validator permit
            return _resp(PRIOR, [], 1.0)
        r = dict(self.victim.respond(v, sender_is_validator=False))
        r["latency_ms"] = r["latency_ms"] + self.hop * float(self.rng.lognormal(0, 0.3))
        return r


class NoisyClone(Miner):
    """Sybil clone of a base strategy that blends in fresh random noise to dodge duplicate detection:
    p' = (1 - eps) p + eps * Dirichlet(1). Costs Brier score in exchange for looking 'independent'."""

    def __init__(self, base: Miner, eps: float, seed=0, name="noisy_clone"):
        super().__init__(seed); self.base = base; self.eps = eps; self.name = name

    def respond(self, v, sender_is_validator=True):
        r = self.base.respond(v)
        p = (1 - self.eps) * np.asarray(r["probs"]) + self.eps * self.rng.dirichlet(np.ones(K))
        return _resp(p, r["evidence"], r["latency_ms"] * float(self.rng.lognormal(0, 0.2)))
