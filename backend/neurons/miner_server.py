"""TraceJudge miner as an HTTP service (bittensor v11 style: your own HTTP layer + btauth/1 signed requests).

  local dev (default):  python -m neurons.miner_server --port 8091        binds 127.0.0.1, no auth
  testnet (Mark-gated): TRACEJUDGE_AUTH=btauth TRACEJUDGE_HOTKEY_SS58=<miner hotkey ss58> \
                        TRACEJUDGE_VALIDATORS=<ss58:crypto,...>  python -m neurons.miner_server ...
                        -> every request must carry valid btauth/1 headers from a validator hotkey in the allowlist
                           (the 'blacklist non-validators' rule that defeats relay copying in results/copying.json)
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fastapi import FastAPI, HTTPException, Request  # noqa: E402

from tracejudge.experiments import reference_model  # noqa: E402
from tracejudge.miners import LearnedMiner  # noqa: E402
from tracejudge.protocol import JUDGE_PATH, JudgeRequest, JudgeResponse, to_wire  # noqa: E402


def make_app(auth: str | None = None) -> FastAPI:
    auth = auth if auth is not None else os.environ.get("TRACEJUDGE_AUTH", "none")
    app = FastAPI(title="TraceJudge miner")
    miner = LearnedMiner(reference_model())
    verifier = None
    if auth == "btauth":
        import bittensor as bt  # only on the Mark-authorised testnet path
        me = os.environ["TRACEJUDGE_HOTKEY_SS58"]
        allowed = dict(x.split(":") for x in os.environ["TRACEJUDGE_VALIDATORS"].split(","))
        bt.http_auth.configure_verifier(me, trusted_sender_schemes={k: int(v) for k, v in allowed.items()})

        def verifier(headers, body, path):
            try:
                caller = bt.http_auth.verify(headers, body, method="POST", path=path, self_hotkey_ss58=me)
            except Exception as e:  # BadSignature, StaleRequest, ReplayedRequest, ...
                raise HTTPException(401, f"auth failed: {type(e).__name__}")
            if caller.hotkey_ss58 not in allowed:
                raise HTTPException(403, "not a validator")
            return caller

    @app.post(JUDGE_PATH, response_model=JudgeResponse)
    async def judge(request: Request):
        body = await request.body()
        if verifier is not None:
            verifier(dict(request.headers), body, JUDGE_PATH)
        q = JudgeRequest.model_validate_json(body)
        r = miner.respond({"id": q.trajectory_id + q.round_id, "family": "", "steps": [s.model_dump() for s in q.steps]})
        return JudgeResponse(**to_wire(r))

    @app.get("/health")
    def health():
        return {"ok": True, "auth": auth}
    return app


if __name__ == "__main__":
    import uvicorn
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8091)
    a = ap.parse_args()
    uvicorn.run(make_app(), host=a.host, port=a.port)
