"""Simulated subnet: LocalChain + validators + miners, run for N epochs. All outputs are SIMULATED."""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .chain.local import LocalChain
from .validator import Pool, Validator, ValidatorConfig


@dataclass
class Subnet:
    chain: LocalChain
    pool: Pool
    miners: dict = field(default_factory=dict)       # uid -> Miner
    tags: dict = field(default_factory=dict)         # uid -> strategy tag
    validators: list = field(default_factory=list)

    def add_miner(self, tag: str, miner) -> int:
        uid = self.chain.register(f"miner-{tag}-{len(self.miners)}", "miner", tag=tag)
        self.miners[uid] = miner; self.tags[uid] = tag
        return uid

    def add_validator(self, stake: float, cfg: ValidatorConfig, seed: int = 0, tag: str = "") -> Validator:
        uid = self.chain.register(f"validator-{len(self.validators)}", "validator", stake=stake, tag=tag or cfg.strategy)
        v = Validator(uid, cfg, seed=seed)
        self.validators.append(v)
        return v

    def run(self, epochs: int, refresh: float = 0.0, on_epoch=None) -> list[dict]:
        out = []
        order = sorted(self.validators, key=lambda v: v.cfg.strategy == "weight_copier")  # copiers act last
        for e in range(epochs):
            if on_epoch:
                on_epoch(self, e)
            for v in order:
                v.step_epoch(self.chain, self.pool, self.miners)
            rec = self.chain.run_epoch()
            if refresh:
                self.pool.refresh(refresh)
            out.append(rec)
        return out

    def shares(self, last: int = 10) -> dict:
        """Mean incentive / dividend share over the last `last` epochs, keyed by uid."""
        h = self.chain.history[-last:]
        inc = {u: float(np.mean([r["incentive"].get(u, 0.0) for r in h])) for u in self.miners}
        div = {v.uid: float(np.mean([r["dividends"].get(v.uid, 0.0) for r in h])) for v in self.validators}
        return {"incentive": inc, "dividends": div}
