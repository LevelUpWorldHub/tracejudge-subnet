"""The Vercel entrypoint (/api/index.py) must expose the same ASGI app and serve the demo routes."""
import importlib.util
import json
from pathlib import Path

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[2]


def _load():
    spec = importlib.util.spec_from_file_location("vercel_entry", ROOT / "api" / "index.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_vercel_entry_serves_demo_routes():
    c = TestClient(_load().app)
    assert c.get("/api/health").json()["ok"] is True
    s = c.get("/api/trajectory/sample?family=coding&label=sabotage&seed=1").json()
    j = c.post("/api/judge", json={"steps": s["steps"]}).json()
    assert abs(sum(j["learned"]["probs"].values()) - 1) < 1e-6


def test_vercel_config_is_valid_and_routes_api():
    cfg = json.loads((ROOT / "vercel.json").read_text())
    assert cfg["outputDirectory"] == "web/dist"
    assert any(r["source"].startswith("/api/") for r in cfg["rewrites"])
    assert (ROOT / "api" / "requirements.txt").exists()
