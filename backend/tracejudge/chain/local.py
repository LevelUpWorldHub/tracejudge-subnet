"""In-memory chain: registration, stake, weights with optional commit-reveal, Yuma epochs, emission accounting.

Units are 'simulated emission' (1.0 per epoch split owner/miners/validators). No TAO, no keys, no network.
Commit-reveal timing follows https://guides.learnbittensor.org/concepts/commit-reveal : weights committed in
epoch t with period p are revealed at the start of epoch t+p and only then enter Yuma Consensus. period=0 means
commit-reveal off (weights are public, and used, in the epoch they are set).
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .. import yuma


@dataclass
class Neuron:
    uid: int
    hotkey: str
    role: str            # "miner" | "validator"
    stake: float = 0.0
    tag: str = ""        # strategy label (simulation bookkeeping only)
    registered_epoch: int = 0


@dataclass
class LocalChain:
    kappa: float = 0.5
    bonds_penalty: float = 1.0
    bonds_alpha: float = 0.1
    commit_reveal_period: int = 0
    epoch: int = 0
    neurons: list[Neuron] = field(default_factory=list)
    _pending: list = field(default_factory=list)        # (reveal_epoch, vuid, weights)
    _revealed: dict = field(default_factory=dict)        # vuid -> weights
    _bonds: np.ndarray | None = None
    history: list = field(default_factory=list)
    emissions: dict = field(default_factory=dict)        # uid -> cumulative

    # -- registration (free here; on a real subnet this burns TAO - see testnet.py)
    def register(self, hotkey: str, role: str, stake: float = 0.0, tag: str = "") -> int:
        uid = len(self.neurons)
        self.neurons.append(Neuron(uid, hotkey, role, stake, tag, self.epoch))
        self._bonds = None if self._bonds is None else self._pad_bonds()
        return uid

    def replace(self, uid: int, hotkey: str, tag: str = "") -> None:
        """Deregister+register into the same uid (churn). Bonds to the uid reset, as on chain."""
        n = self.neurons[uid]
        n.hotkey, n.tag, n.registered_epoch = hotkey, tag, self.epoch
        if self._bonds is not None and n.role == "miner":
            self._bonds[:, self._miner_uids().index(uid)] = 0.0
        for w in self._revealed.values():
            w.pop(uid, None)

    def _miner_uids(self):
        return [n.uid for n in self.neurons if n.role == "miner"]

    def _val_uids(self):
        return [n.uid for n in self.neurons if n.role == "validator"]

    def _pad_bonds(self):
        V, M = len(self._val_uids()), len(self._miner_uids())
        B = np.zeros((V, M)); b = self._bonds
        B[: b.shape[0], : b.shape[1]] = b
        return B

    # -- weights
    def set_weights(self, validator_uid: int, weights: dict[int, float]) -> None:
        if self.neurons[validator_uid].role != "validator":
            raise PermissionError("only validators set weights")
        w = {int(k): float(v) for k, v in weights.items() if v > 0}
        if self.commit_reveal_period == 0:
            self._revealed[validator_uid] = w
        else:
            self._pending.append((self.epoch + self.commit_reveal_period, validator_uid, w))

    def visible_weights(self) -> dict[int, dict[int, float]]:
        return {k: dict(v) for k, v in self._revealed.items()}

    def _reveal_due(self):
        keep = []
        for (e, v, w) in self._pending:
            if e <= self.epoch:
                self._revealed[v] = w
            else:
                keep.append((e, v, w))
        self._pending = keep

    def metagraph(self) -> dict:
        last = self.history[-1] if self.history else {}
        return {"epoch": self.epoch, "neurons": [n.__dict__ | {"incentive": last.get("incentive", {}).get(n.uid, 0.0),
                                                                "dividends": last.get("dividends", {}).get(n.uid, 0.0)} for n in self.neurons]}

    def run_epoch(self) -> dict:
        vu, mu = self._val_uids(), self._miner_uids()
        W = np.zeros((len(vu), len(mu)))
        for i, v in enumerate(vu):
            for j, m in enumerate(mu):
                W[i, j] = self._revealed.get(v, {}).get(m, 0.0)
        S = np.array([self.neurons[v].stake for v in vu], float)
        if self._bonds is not None and self._bonds.shape != W.shape:
            self._bonds = self._pad_bonds()
        if W.sum() == 0:
            res = {"incentive": np.zeros(len(mu)), "dividends": np.zeros(len(vu)), "bonds": self._bonds, "vtrust": np.zeros(len(vu))}
        else:
            res = yuma.epoch(W, S, self._bonds, self.kappa, self.bonds_penalty, self.bonds_alpha)
            self._bonds = res["bonds"]
        inc = {m: float(x) for m, x in zip(mu, res["incentive"])}
        div = {v: float(x) for v, x in zip(vu, res["dividends"])}
        for m, x in inc.items():
            self.emissions[m] = self.emissions.get(m, 0.0) + yuma.EMISSION_SPLIT["miners"] * x
        for v, x in div.items():
            self.emissions[v] = self.emissions.get(v, 0.0) + yuma.EMISSION_SPLIT["validators"] * x
        rec = {"epoch": self.epoch, "incentive": inc, "dividends": div,
               "vtrust": {v: float(x) for v, x in zip(vu, res["vtrust"])}}
        self.history.append(rec)
        self.epoch += 1
        self._reveal_due()
        return rec
