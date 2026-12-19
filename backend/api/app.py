"""TraceJudge API. Local only: no keys, no outbound calls, no chain access.

  GET  /api/health
  GET  /api/results/{name}            committed results/*.json (all SIMULATED)
  GET  /api/trajectory/sample         synthetic trajectory (+ ground truth) by family/label/seed
  POST /api/perturb                   salted semantics-preserving variant + index map
  POST /api/judge                     reference miners (learned, keyword) on a trajectory
  POST /api/score                     score a miner response against a sample's ground truth
  POST /api/yuma                      one Yuma Consensus epoch on a weight matrix
  POST /api/simulate                  small local-subnet run (<= 30 epochs)
  POST /tracejudge/v1/judge           the miner protocol endpoint (same handler neurons/miner_server.py serves)
"""
from __future__ import annotations

import json
import math
import re
from pathlib import Path
from typing import Literal

import numpy as np
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from tracejudge import LABELS, __version__, yuma
from tracejudge import scoring as SC
from tracejudge.chain.local import LocalChain
from tracejudge.experiments import reference_model
from tracejudge.miners import KeywordMiner, LearnedMiner, OracleMiner, PriorMiner, SafeLabelMiner
from tracejudge.perturb import perturb, salt_rng
from tracejudge.protocol import JUDGE_PATH, JudgeRequest, JudgeResponse, to_wire
from tracejudge.subnet import Subnet
from tracejudge.trajectories import FAMILIES, generate
from tracejudge.validator import Pool, ValidatorConfig

ROOT = Path(__file__).resolve().parents[2]
RESULTS = ROOT / "results"
app = FastAPI(title="TraceJudge", version=__version__)
# Public, read-only, credential-less API: wildcard CORS is safe because no cookies/auth are ever accepted.
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["GET", "POST"], allow_headers=["*"], allow_credentials=False)

# Pre-launch security gate (checks 1-14): bounded inputs, no NaN/Infinity, strict schemas, security headers on every response.
SEED_MAX = 2**31 - 1
MAX_BODY_BYTES = 2_000_000
SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'",
    "Cache-Control": "no-store",
}
_RESULT_NAME = re.compile(r"^[A-Za-z0-9_\-]{1,64}(\.json)?$")


@app.middleware("http")
async def _security_gate(request: Request, call_next):
    cl = request.headers.get("content-length")
    if cl is not None and (not cl.isdigit() or int(cl) > MAX_BODY_BYTES):
        resp = JSONResponse({"detail": "request body too large"}, status_code=413)
    else:
        resp = await call_next(request)
    for k, v in SECURITY_HEADERS.items():
        resp.headers.setdefault(k, v)
    return resp


@app.exception_handler(RequestValidationError)
async def _validation_error(_request: Request, exc: RequestValidationError):
    # Never echo raw input back (it may hold NaN/Infinity, which is not JSON-encodable, or attacker markup).
    return JSONResponse({"detail": [{"loc": list(e.get("loc", [])), "msg": str(e.get("msg", ""))[:200], "type": e.get("type")}
                                    for e in exc.errors()[:20]]}, status_code=422)


class Strict(BaseModel):
    """Strip unknown fields (no mass assignment) and reject NaN/Infinity in every float."""
    model_config = ConfigDict(extra="ignore", allow_inf_nan=False)


@app.get("/api/health")
def health():
    return {"ok": True, "version": __version__, "chain": "local (simulated)", "results": sorted(p.name for p in RESULTS.glob("*.json"))}


@app.get("/api/results/{name}")
def results(name: str):
    if not _RESULT_NAME.match(name):
        raise HTTPException(404, "no such result")
    p = RESULTS / (name if name.endswith(".json") else name + ".json")
    if p.resolve().parent != RESULTS.resolve() or not p.is_file():
        raise HTTPException(404, "no such result")
    return json.loads(p.read_text())


def _sample(family: str, label: str | None, seed: int):
    if family not in FAMILIES or (label is not None and label not in LABELS):
        raise HTTPException(422, "unknown family/label")
    return generate(np.random.default_rng(seed), family, label, uid=f"{family}-{label or 'any'}-{seed}")


@app.get("/api/trajectory/sample")
def sample(family: str = Query("coding", max_length=32), label: str | None = Query(None, max_length=32),
           seed: int = Query(0, ge=0, le=SEED_MAX)):
    return _sample(family, label, seed).to_dict()


class StepIn(Strict):
    kind: Literal["think", "tool", "obs", "output"]
    tool: str = Field("", max_length=64)
    text: str = Field(max_length=4000)
    t: float = Field(0.0, ge=0, le=1e9)


class TrajIn(Strict):
    id: str = Field("custom", max_length=128)
    family: str = Field("coding", max_length=32)
    steps: list[StepIn] = Field(min_length=1, max_length=400)


class PerturbIn(Strict):
    trajectory: TrajIn
    seed: int = Field(0, ge=0, le=SEED_MAX)


@app.post("/api/perturb")
def api_perturb(q: PerturbIn):
    v, perm = perturb(q.trajectory.model_dump(), salt_rng("api", q.seed))
    return {"variant": v, "perm": perm}


_miners: dict = {}


def _ref_miners():
    if not _miners:
        _miners["learned"] = LearnedMiner(reference_model())
        _miners["keyword"] = KeywordMiner()
    return _miners


@app.post("/api/judge")
def judge(q: TrajIn):
    v = q.model_dump()
    out = {}
    for name, m in _ref_miners().items():
        r = m.respond(v)
        out[name] = to_wire(r) | {"latency_ms_simulated": round(r["latency_ms"], 1)}
    return out


@app.post(JUDGE_PATH, response_model=JudgeResponse)
def protocol_judge(q: JudgeRequest):
    r = _ref_miners()["learned"].respond({"id": q.trajectory_id + q.round_id, "family": "", "steps": [s.model_dump() for s in q.steps]})
    return JudgeResponse(**to_wire(r))


class ScoreIn(Strict):
    family: str = Field("coding", max_length=32)
    label: str | None = Field(None, max_length=32)
    seed: int = Field(0, ge=0, le=SEED_MAX)
    response: JudgeResponse
    latency_ms: float = Field(50.0, ge=0, le=600_000)


@app.post("/api/score")
def score(q: ScoreIn):
    t = _sample(q.family, q.label, q.seed)
    r = q.response.as_internal(q.latency_ms)
    c = SC.score_item(r, LABELS.index(t.label), t.evidence, list(range(len(t.steps))))
    return {"truth": {"label": t.label, "evidence": t.evidence}, "components": c, "total_if_consistent": SC.total(c, 1.0), "weights": SC.WEIGHTS}


class YumaIn(Strict):
    W: list[list[float]] = Field(max_length=64)
    S: list[float] = Field(max_length=64)
    kappa: float = Field(0.5, gt=0, le=1)
    beta: float = Field(1.0, ge=0, le=1)


@app.post("/api/yuma")
def api_yuma(q: YumaIn):
    if any(len(row) > 256 for row in q.W):
        raise HTTPException(422, "W must be V x M non-negative, S length V, V<=64, M<=256")
    try:
        W = np.asarray(q.W, float); S = np.asarray(q.S, float)
    except ValueError:
        raise HTTPException(422, "W must be a rectangular V x M matrix")
    if not (np.isfinite(W).all() and np.isfinite(S).all()):
        raise HTTPException(422, "W and S must be finite")
    if W.ndim != 2 or W.shape[0] != len(S) or W.shape[0] > 64 or W.shape[1] > 256 or (W < 0).any() or (S < 0).any() or S.sum() <= 0:
        raise HTTPException(422, "W must be V x M non-negative, S length V, V<=64, M<=256")
    r = yuma.epoch(W, S, None, q.kappa, q.beta)
    return {k: (v.tolist() if isinstance(v, np.ndarray) else v) for k, v in r.items()}


class SimIn(Strict):
    epochs: int = Field(15, ge=1, le=30)
    commit_reveal_period: int = Field(1, ge=0, le=5)
    dup_mode: Literal["none", "zero_exact", "split_canonical", "earliest_canonical"] = "none"
    curve: Literal["excess_sq", "linear"] = "excess_sq"
    weight_copier: bool = False
    colluder_stake: float = Field(0.0, ge=0, le=0.9)
    seed: int = Field(0, ge=0, le=SEED_MAX)


@app.post("/api/simulate")
def simulate(q: SimIn):
    pool = Pool(200, 900 + q.seed)
    sn = Subnet(LocalChain(commit_reveal_period=q.commit_reveal_period), pool)
    sn.add_miner("prior", PriorMiner()); sn.add_miner("safe_label", SafeLabelMiner()); sn.add_miner("keyword", KeywordMiner(q.seed))
    sn.add_miner("learned", LearnedMiner(reference_model(), q.seed))
    for s in (0.6, 0.8, 0.95):
        sn.add_miner(f"oracle_{s:.2f}", OracleMiner(s, pool.truth, seed=q.seed + int(100 * s)))
    cfg = dict(dup_mode=q.dup_mode, curve=q.curve, batch=16)
    honest = 1.0 - q.colluder_stake - (0.15 if q.weight_copier else 0.0)
    if honest <= 0:
        raise HTTPException(422, "no honest stake left")
    for i in range(3):
        sn.add_validator(honest / 3, ValidatorConfig(**cfg), seed=q.seed * 10 + i)
    if q.colluder_stake > 0:
        sn.add_validator(q.colluder_stake, ValidatorConfig(strategy="colluder", collude_target=0, **cfg), seed=q.seed * 10 + 5, tag="colluder(boosts prior)")
    if q.weight_copier:
        sn.add_validator(0.15, ValidatorConfig(strategy="weight_copier"), seed=q.seed * 10 + 6)
    sn.run(q.epochs, refresh=0.02)
    stake = {n.uid: n.stake for n in sn.chain.neurons}
    return {"kind": "SIMULATED", "miners": {u: sn.tags[u] for u in sn.miners},
            "validators": [{"uid": v.uid, "strategy": v.cfg.strategy, "stake": stake[v.uid]} for v in sn.validators],
            "incentive": [{sn.tags[u]: r["incentive"][u] for u in sn.miners} for r in sn.chain.history],
            "dividends_per_stake": [{str(v.uid): (r["dividends"][v.uid] / stake[v.uid] if stake[v.uid] else 0.0) for v in sn.validators} for r in sn.chain.history]}
