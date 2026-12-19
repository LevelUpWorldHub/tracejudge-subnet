"""Validator-side HTTP transport: wraps a remote miner endpoint so the reference Validator can query it exactly like
an in-process miner. Optional btauth/1 signing (testnet path) via bittensor.http_auth.sign."""
from __future__ import annotations

import json
import time

import httpx

from tracejudge.protocol import JUDGE_PATH, JudgeResponse


class HttpMiner:
    name = "http_miner"
    blacklist_non_validators = True

    def __init__(self, base_url: str, client: httpx.Client | None = None, wallet=None, receiver_ss58: str | None = None, timeout_s: float = 12.0):
        self.url = base_url.rstrip("/") + JUDGE_PATH
        self.client = client or httpx.Client(timeout=timeout_s)
        self.wallet, self.receiver = wallet, receiver_ss58
        self.n = 0

    def respond(self, variant: dict, sender_is_validator: bool = True) -> dict:
        self.n += 1
        body = json.dumps({"round_id": f"r{self.n}", "trajectory_id": variant["id"], "steps": variant["steps"]}).encode()
        headers = {"content-type": "application/json"}
        if self.wallet is not None:
            import bittensor as bt
            headers |= bt.http_auth.sign(self.wallet, method="POST", path=JUDGE_PATH, body=body, receiver_ss58=self.receiver)
        t0 = time.perf_counter()
        try:
            r = self.client.post(self.url, content=body, headers=headers)
            r.raise_for_status()
            resp = JudgeResponse.model_validate(r.json())
        except Exception:
            return {"probs": [0.0, 0.0, 0.0, 0.0], "evidence": [], "latency_ms": 1e9}   # invalid -> scores 0
        return resp.as_internal((time.perf_counter() - t0) * 1000)
