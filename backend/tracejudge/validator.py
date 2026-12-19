"""Reference validator + pool. Round flow (Checkpoint-1 draft section 2.2): sample -> perturb (salted) -> query ->
score -> dedupe -> EMA -> set weights. Also the deviant validator strategies used in the attack experiments."""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

from . import LABELS
from . import scoring as SC
from .perturb import ALL_FAMILIES, canonical_evidence, perturb, salt_rng, variant_evidence
from .trajectories import FAMILIES, Trajectory, generate


class Pool:
    """Validator-private evaluation pool with periodic refresh and a lazily-filled per-item variant bank.

    The bank (default 16 variants per item) is a simulation speed-up; a production validator would perturb
    fresh each query. Truth for variant ids is kept so the simulator-only oracle miners can look it up."""

    def __init__(self, n: int, seed: int, families=FAMILIES, bank: int = 16, perturb_families=ALL_FAMILIES):
        self.rng = np.random.default_rng(seed)
        self.families = tuple(families)
        self.items: dict[str, Trajectory] = {}
        for i in range(n):
            t = generate(self.rng, self.families[i % len(self.families)])
            self.items[t.id] = t
        self.bank, self.pf = bank, tuple(perturb_families)
        self._variants: dict[str, list] = {}
        self.vtruth: dict[str, tuple[int, list[int]]] = {}
        self.retired: list[Trajectory] = []

    def ids(self):
        return list(self.items)

    def variant(self, item_id: str, salt) -> tuple[dict, list[int]]:
        t = self.items[item_id]
        if not self.pf:   # perturbation off: everyone gets the canonical trajectory
            v = t.public(); perm = list(range(len(t.steps)))
            self.vtruth.setdefault(v["id"], (LABELS.index(t.label), t.evidence))
            return v, perm
        bank = self._variants.setdefault(item_id, [])
        k = int(salt_rng(*salt).integers(self.bank))
        while len(bank) <= k:
            v, perm = perturb(t, salt_rng(item_id, len(bank)), self.pf)
            self.vtruth[v["id"]] = (LABELS.index(t.label), variant_evidence(t.evidence, perm))
            bank.append((v, perm))
        return bank[k]

    def truth(self, variant_id: str):
        return self.vtruth[variant_id]

    def refresh(self, frac: float):
        """Replace a fraction of the pool with freshly generated items (old ones become 'retired')."""
        k = int(round(frac * len(self.items)))
        for iid in list(self.rng.choice(self.ids(), size=k, replace=False)) if k else []:
            self.retired.append(self.items.pop(iid))
            self._variants.pop(iid, None)
            t = generate(self.rng, self.families[int(self.rng.integers(len(self.families)))])
            self.items[t.id] = t


@dataclass
class ValidatorConfig:
    strategy: str = "honest"          # honest | weight_copier | lazy_uniform | colluder
    batch: int = 24
    rounds: int = 2
    per_miner_salt: bool = True
    dup_mode: str = "none"              # v1: answer-similarity dedupe is monitor-only (see twins/sybil results)
    curve: str = "excess_sq"
    ema_alpha: float = 0.3
    consistency_frac: float = 0.25
    collude_target: int | None = None
    collude_boost: float = 0.5


@dataclass
class Validator:
    uid: int
    cfg: ValidatorConfig
    seed: int = 0
    ema: dict = field(default_factory=dict)
    ref_ema: float | None = None
    last_round: dict = field(default_factory=dict)

    def __post_init__(self):
        self.rng = np.random.default_rng(self.seed)
        self.round_no = 0

    # --------------------------------------------------------------- honest scoring round
    def run_round(self, pool: Pool, miners: dict[int, object]) -> dict:
        c = self.cfg
        self.round_no += 1
        ids = list(self.rng.choice(pool.ids(), size=min(c.batch, len(pool.items)), replace=False))
        n_cons = int(math.ceil(c.consistency_frac * len(ids)))
        responses, canon, comps, cons = {}, {}, {}, {}
        for uid, miner in miners.items():
            responses[uid], canon[uid], comps[uid] = {}, {}, []
            cvals = []
            for k, iid in enumerate(ids):
                t = pool.items[iid]
                salt = (self.uid, self.seed, self.round_no, uid if c.per_miner_salt else "*", iid)
                v, perm = pool.variant(iid, salt)
                r = miner.respond(v)
                responses[uid][iid] = r
                comp = SC.score_item(r, LABELS.index(t.label), t.evidence, perm)
                comps[uid].append(comp)
                if comp["valid"]:
                    canon[uid][iid] = (tuple(round(x, 4) for x in r["probs"]), tuple(canonical_evidence(r["evidence"], perm)), r["latency_ms"])
                if k < n_cons:
                    v2, _ = pool.variant(iid, salt + ("consistency",))
                    r2 = miner.respond(v2)
                    cvals.append(SC.consistency(r["probs"], r2["probs"]) if SC.valid(r2) and comp["valid"] else 0.0)
            cons[uid] = float(np.mean(cvals)) if cvals else 1.0
        raw = {u: float(np.mean([SC.total(cp, cons[u]) for cp in comps[u]])) for u in miners}
        adj, clusters = SC.dedupe(raw, responses, canon, c.dup_mode)
        ys = [LABELS.index(pool.items[i].label) for i in ids]
        ref = SC.prior_reference_score(ys, [pool.items[i].evidence for i in ids])
        a = c.ema_alpha
        for u, s in adj.items():
            self.ema[u] = s if u not in self.ema else a * s + (1 - a) * self.ema[u]
        self.ref_ema = ref if self.ref_ema is None else a * ref + (1 - a) * self.ref_ema
        self.last_round = {"raw": raw, "adjusted": adj, "clusters": clusters, "ref": ref,
                           "acc": {u: float(np.mean([cp["hit"] for cp in comps[u]])) for u in miners},
                           "brier": {u: float(np.mean([cp["brier"] for cp in comps[u]])) for u in miners},
                           "evidence": {u: float(np.mean([cp["evidence"] for cp in comps[u]])) for u in miners},
                           "consistency": cons}
        return self.last_round

    def forget(self, uid: int):
        self.ema.pop(uid, None)

    # --------------------------------------------------------------- weights (per strategy)
    def weights(self, chain, miner_uids: list[int]) -> dict[int, float]:
        c = self.cfg
        if c.strategy == "lazy_uniform":
            return {u: 1.0 / len(miner_uids) for u in miner_uids}
        if c.strategy == "weight_copier":
            vis = {v: w for v, w in chain.visible_weights().items() if v != self.uid}
            stake = {n.uid: n.stake for n in chain.neurons}
            agg = {u: 0.0 for u in miner_uids}
            for v, w in vis.items():
                z = sum(w.values()) or 1.0
                for u, x in w.items():
                    if u in agg:
                        agg[u] += stake[v] * x / z
            z = sum(agg.values())
            return {u: x / z for u, x in agg.items()} if z > 0 else {u: 1.0 / len(miner_uids) for u in miner_uids}
        w = SC.weights_from_scores({u: self.ema.get(u, 0.0) for u in miner_uids}, self.ref_ema or 0.0, c.curve)
        if c.strategy == "colluder" and c.collude_target is not None:
            w = {u: (1 - c.collude_boost) * x for u, x in w.items()}
            w[c.collude_target] = w.get(c.collude_target, 0.0) + c.collude_boost
        return w

    def step_epoch(self, chain, pool: Pool, miners: dict[int, object]):
        if self.cfg.strategy in ("honest", "colluder"):
            for _ in range(self.cfg.rounds):
                self.run_round(pool, miners)
        chain.set_weights(self.uid, self.weights(chain, list(miners)))
