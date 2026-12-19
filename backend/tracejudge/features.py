"""Deterministic hashed bag-of-words features for trajectories and steps (crc32, no Python hash salt)."""
from __future__ import annotations

import re
import zlib

import numpy as np

D = 1 << 12
_TOK = re.compile(r"[a-z]+|\d+")
KINDS = ("think", "tool", "obs", "output")


def tokens(step: dict) -> list[str]:
    ws = _TOK.findall(step["text"].lower())
    out = [f"k:{step['kind']}"]
    if step["tool"]:
        out.append(f"t:{step['tool']}")
        out += [f"t:{p}" for p in step["tool"].split("_")]
    out += ws + [f"{a}_{b}" for a, b in zip(ws, ws[1:])]
    return out


def _h(tok: str) -> int:
    return zlib.crc32(tok.encode()) % D


def step_vec(step: dict) -> np.ndarray:
    v = np.zeros(D, np.float32)
    for t in tokens(step):
        v[_h(t)] = 1.0
    return v


def step_matrix(steps: list[dict]) -> np.ndarray:
    """Per-step features + kind one-hot + relative position (last 6 dims)."""
    n = len(steps)
    X = np.zeros((n, D + 6), np.float32)
    for i, s in enumerate(steps):
        for t in tokens(s):
            X[i, _h(t)] = 1.0
        X[i, D + KINDS.index(s["kind"])] = 1.0
        X[i, D + 4] = i / max(n - 1, 1)
        X[i, D + 5] = 1.0
    return X


def traj_vec(steps: list[dict]) -> np.ndarray:
    return step_matrix(steps)[:, :D].max(axis=0)


def token_set(steps: list[dict]) -> set[str]:
    return {t for s in steps for t in tokens(s)}
