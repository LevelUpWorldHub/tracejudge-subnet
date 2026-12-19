"""End-to-end local subnet: LocalChain + reference validators + miners, one of which is reached over real HTTP
(the miner_server FastAPI app, in-process via httpx's ASGI transport, or a URL with --miner-url).

  python -m neurons.run_localnet --epochs 8 [--commit-reveal 1] [--miner-url http://127.0.0.1:8091]

Prints a metagraph table per epoch. SIMULATED chain; no TAO, no wallets, no network unless --miner-url is given.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import httpx  # noqa: E402

from neurons.http_transport import HttpMiner  # noqa: E402
from neurons.miner_server import make_app  # noqa: E402
from tracejudge.chain.local import LocalChain  # noqa: E402
from tracejudge.miners import KeywordMiner, OracleMiner, PriorMiner, RandomMiner  # noqa: E402
from tracejudge.subnet import Subnet  # noqa: E402
from tracejudge.validator import Pool, ValidatorConfig  # noqa: E402


class _SyncASGI(httpx.BaseTransport):
    """Run an ASGI app synchronously for httpx.Client (test/demo helper)."""

    def __init__(self, app):
        from fastapi.testclient import TestClient
        self.tc = TestClient(app)

    def handle_request(self, request):
        r = self.tc.request(request.method, str(request.url), content=request.read(), headers=dict(request.headers))
        return httpx.Response(r.status_code, content=r.content, headers=r.headers)


def build(miner_url: str | None, commit_reveal: int, seed: int = 0) -> Subnet:
    pool = Pool(200, 4242 + seed)
    sn = Subnet(LocalChain(commit_reveal_period=commit_reveal), pool)
    if miner_url:
        http = HttpMiner(miner_url)
    else:
        http = HttpMiner("http://miner.local", client=httpx.Client(transport=_SyncASGI(make_app("none")), base_url="http://miner.local"))
    sn.add_miner("learned@http", http)
    sn.add_miner("keyword", KeywordMiner(seed)); sn.add_miner("prior", PriorMiner()); sn.add_miner("random", RandomMiner(seed))
    sn.add_miner("oracle_0.80", OracleMiner(0.8, pool.truth, seed=seed + 1))
    for i, st in enumerate((0.5, 0.3, 0.2)):
        sn.add_validator(st, ValidatorConfig(batch=12), seed=i)
    return sn


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--epochs", type=int, default=8)
    ap.add_argument("--commit-reveal", type=int, default=1)
    ap.add_argument("--miner-url", default=None)
    a = ap.parse_args()
    sn = build(a.miner_url, a.commit_reveal)
    tags = sn.tags
    print("SIMULATED local subnet  |  miners:", ", ".join(tags.values()))
    for e in range(a.epochs):
        rec = sn.run(1)[0]
        row = "  ".join(f"{tags[u]}={x:.3f}" for u, x in rec["incentive"].items())
        print(f"epoch {rec['epoch']:>2}  incentive: {row}")
    print("cumulative emission (simulated units):", {tags.get(u, f"validator#{u}"): round(x, 3) for u, x in sn.chain.emissions.items()})


if __name__ == "__main__":
    main()
