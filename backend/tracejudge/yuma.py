"""Pure-python Yuma Consensus, re-implemented from the public description (NOT the Subtensor source):
https://guides.learnbittensor.org/learn/yuma-consensus (page "last updated Aug 03, 2026", fetched 2026-12-04).

  clipping benchmark  Wbar_j = max w such that sum_i S_i [W_ij >= w] >= kappa      (kappa default 0.5)
  clipped weight      Wbar_ij = min(W_ij, Wbar_j)
  miner rank          R_j = sum_i S_i Wbar_ij ;  M_j = R_j / sum_k R_k
  bond weight         Wtil_ij = (1 - beta) W_ij + beta Wbar_ij                       (beta = bonds penalty)
  instant bond        dB_ij = S_i Wtil_ij / sum_k S_k Wtil_kj
  EMA bond            B_ij <- alpha dB_ij + (1 - alpha) B_ij
  validator share     V_i = sum_j B_ij M_j

Not modelled: liquid alpha, Yuma3, stake-normalisation details, u16 quantisation, max-weight limits, the
validator-permit cap. Defaults for beta and alpha below are our assumptions ([Unconfirmed] against chain state).
"""
from __future__ import annotations

import numpy as np

EMISSION_SPLIT = {"owner": 0.18, "miners": 0.41, "validators": 0.41}  # bittensor.com/docs/concepts/emissions


def clip_benchmark(W: np.ndarray, S: np.ndarray, kappa: float) -> np.ndarray:
    V, M = W.shape
    bench = np.zeros(M)
    for j in range(M):
        order = np.argsort(-W[:, j])
        cum = np.cumsum(S[order])
        k = int(np.searchsorted(cum, kappa - 1e-12))
        bench[j] = W[order[min(k, V - 1)], j]
    return bench


def epoch(W: np.ndarray, S: np.ndarray, B: np.ndarray | None, kappa: float = 0.5, beta: float = 1.0, alpha: float = 0.1) -> dict:
    """One Yuma epoch. W: (V, M) row-normalised weights; S: (V,) stake; B: previous bonds (V, M) or None."""
    S = np.asarray(S, float); S = S / S.sum()
    W = np.asarray(W, float)
    rs = W.sum(1, keepdims=True); W = np.divide(W, rs, out=np.zeros_like(W), where=rs > 0)
    bench = clip_benchmark(W, S, kappa)
    Wc = np.minimum(W, bench[None, :])
    R = S @ Wc
    Mshare = R / R.sum() if R.sum() > 0 else np.zeros_like(R)
    Wt = (1 - beta) * W + beta * Wc
    num = S[:, None] * Wt
    den = num.sum(0, keepdims=True)
    dB = np.divide(num, den, out=np.zeros_like(num), where=den > 0)
    B = dB if B is None else alpha * dB + (1 - alpha) * B
    V = B @ Mshare
    Vshare = V / V.sum() if V.sum() > 0 else np.zeros_like(V)
    vtrust = (Wc.sum(1))  # fraction of each validator's weight that survived clipping
    return {"incentive": Mshare, "dividends": Vshare, "bonds": B, "benchmark": bench, "clipped": Wc, "vtrust": vtrust, "rank": R}
