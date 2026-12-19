"""Honesty guards on committed results (skipped if results/ has not been generated)."""
import json

import pytest

from api.app import RESULTS

need = pytest.mark.skipif(not (RESULTS / "summary.json").exists(), reason="run `make reproduce` first")


def R(n):
    return json.loads((RESULTS / f"{n}.json").read_text())


@need
def test_everything_labelled_simulated():
    for p in RESULTS.glob("*.json"):
        d = json.loads(p.read_text())
        if "kind" in d:
            assert d["kind"].startswith(("SIMULATED", "EXACT")), p.name
    assert R("summary")["label"].startswith("SIMULATED")


@need
def test_collusion_threshold_is_kappa():
    r = R("collusion")["results"]
    assert all(r[x]["target_share"]["mean"] < 0.02 for x in ("0.1", "0.2", "0.3", "0.4", "0.45"))
    assert all(r[x]["target_share"]["mean"] > 0.2 for x in ("0.55", "0.6", "0.7"))


@need
def test_summary_matches_sources():
    s = R("summary")
    assert s["field"]["trivial_share_excess_sq"] == R("field")["curves"]["excess_sq"]["trivial_share"]["mean"]
    assert s["proper_scoring"]["argmax_T_brier"] == 1.0


@need
def test_unverified_claims_marked():
    s = R("summary")
    assert s["unverified"] and all(u["status"].startswith(("UNVERIFIED", "CONFLICTING", "PARTLY")) for u in s["unverified"])
    assert all(c["status"].startswith("verified") for c in s["citations"])
