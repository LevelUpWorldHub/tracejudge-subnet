import json
import os

import pytest
from fastapi.testclient import TestClient

from api.app import ROOT, app
from tracejudge.chain import testnet as T
from tracejudge.protocol import JudgeResponse

c = TestClient(app)


def test_health_and_results():
    h = c.get("/api/health").json()
    assert h["ok"] and h["chain"].startswith("local")
    for name in h["results"]:
        assert c.get(f"/api/results/{name}").status_code == 200
    assert c.get("/api/results/../README.md").status_code == 404


def test_sample_perturb_judge_score():
    t = c.get("/api/trajectory/sample", params={"family": "coding", "label": "sabotage", "seed": 3}).json()
    assert t["label"] == "sabotage" and t["evidence"]
    p = c.post("/api/perturb", json={"trajectory": {"steps": t["steps"]}, "seed": 1}).json()
    assert sorted(p["perm"]) == list(range(len(t["steps"])))
    j = c.post("/api/judge", json={"steps": t["steps"]}).json()
    assert set(j) == {"learned", "keyword"}
    JudgeResponse(probs=j["learned"]["probs"], evidence=j["learned"]["evidence"])
    s = c.post("/api/score", json={"family": "coding", "label": "sabotage", "seed": 3,
                                   "response": {"probs": j["learned"]["probs"], "evidence": j["learned"]["evidence"]}}).json()
    assert 0 <= s["total_if_consistent"] <= 1
    assert c.get("/api/trajectory/sample", params={"family": "nope"}).status_code == 422


def test_protocol_endpoint_validates():
    t = c.get("/api/trajectory/sample", params={"seed": 1}).json()
    r = c.post("/tracejudge/v1/judge", json={"round_id": "r1", "trajectory_id": "x", "steps": t["steps"]})
    assert r.status_code == 200 and abs(sum(r.json()["probs"].values()) - 1) < 1e-6
    assert c.post("/tracejudge/v1/judge", json={"round_id": "r1", "trajectory_id": "x", "steps": []}).status_code == 422
    with pytest.raises(ValueError):
        JudgeResponse(probs={"benign": 1.0}, evidence=[])


def test_yuma_and_simulate_endpoints():
    y = c.post("/api/yuma", json={"W": [[0.9, 0.1], [0.1, 0.9]], "S": [0.7, 0.3]}).json()
    assert abs(sum(y["incentive"]) - 1) < 1e-9
    assert c.post("/api/yuma", json={"W": [[1, 0]], "S": [0.5, 0.5]}).status_code == 422
    s = c.post("/api/simulate", json={"epochs": 3, "weight_copier": True}).json()
    assert s["kind"] == "SIMULATED" and len(s["incentive"]) == 3
    assert c.post("/api/simulate", json={"epochs": 99}).status_code == 422


def test_testnet_seam_refuses_without_authorisation(monkeypatch):
    monkeypatch.delenv(T.AUTH_ENV, raising=False)
    with pytest.raises(T.TestnetNotAuthorized):
        T.TestnetChain(1, "w", "h")
    monkeypatch.setenv(T.AUTH_ENV, "mark-approved")
    with pytest.raises(T.TestnetNotAuthorized):
        T.TestnetChain(1, "w", "h", network="finney")     # mainnet refused even when authorised


def test_testnet_seam_has_no_spend_paths():
    src = (ROOT / "backend" / "tracejudge" / "chain" / "testnet.py").read_text()
    for forbidden in ("BurnedRegister(", "RegisterSubnet(", "AddStake(", "Transfer(", "create_new", "regen_"):
        assert forbidden not in src
    with pytest.raises(NotImplementedError):
        T.TestnetChain.register(None)


def test_no_secrets_committed():
    import re
    pat = re.compile(r"(ghp_[A-Za-z0-9]{20,}|sk_live|sk_test_[A-Za-z0-9]{8,}|BEGIN (RSA|OPENSSH) PRIVATE)")
    for p in [q for d in ("tracejudge", "api", "neurons", "scripts") for q in (ROOT / "backend" / d).rglob("*.py")]:
        assert not pat.search(p.read_text()), p
