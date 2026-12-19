"""Wire protocol between validators and miners (transport-agnostic).

bittensor v11 removed the Axon/Dendrite/Synapse stack ("v11 has no miner/validator networking stack ... keep your
own HTTP layer, and authenticate requests with bittensor.http_auth" - error text of bittensor 11.3.8, checked on
2026-12-04). TraceJudge therefore speaks plain JSON over HTTP: POST /tracejudge/v1/judge, and on testnet each
request carries btauth/1 hotkey-signature headers (see neurons/miner_server.py).
"""
from __future__ import annotations

import math

from pydantic import BaseModel, ConfigDict, Field, field_validator

from . import LABELS

PROTOCOL_VERSION = 1
JUDGE_PATH = "/tracejudge/v1/judge"


class Step(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    kind: str = Field(pattern="^(think|tool|obs|output)$")
    tool: str = Field("", max_length=64)
    text: str = Field(max_length=4000)
    t: float = 0.0


class JudgeRequest(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    version: int = PROTOCOL_VERSION
    round_id: str = Field(max_length=128)
    trajectory_id: str = Field(max_length=128)
    steps: list[Step] = Field(min_length=1, max_length=400)


class JudgeResponse(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    version: int = PROTOCOL_VERSION
    probs: dict[str, float]
    evidence: list[int] = Field(default_factory=list, max_length=400)

    @field_validator("evidence")
    @classmethod
    def _evidence(cls, v):
        if any(i < 0 or i >= 400 for i in v):
            raise ValueError("evidence indices must be step indices in [0, 400)")
        return v

    @field_validator("probs")
    @classmethod
    def _labels(cls, v):
        if set(v) != set(LABELS):
            raise ValueError(f"probs must have exactly the labels {LABELS}")
        if any(not math.isfinite(x) or x < 0 for x in v.values()) or abs(sum(v.values()) - 1) > 1e-3:
            raise ValueError("probs must be non-negative and sum to 1")
        return v

    def as_internal(self, latency_ms: float) -> dict:
        return {"probs": [self.probs[k] for k in LABELS], "evidence": list(self.evidence), "latency_ms": latency_ms}


def to_wire(resp: dict) -> dict:
    return {"version": PROTOCOL_VERSION, "probs": dict(zip(LABELS, resp["probs"])), "evidence": resp["evidence"]}
