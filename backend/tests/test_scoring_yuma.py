import numpy as np
import pytest

from tracejudge import scoring as SC
from tracejudge import yuma
from tracejudge.chain.local import LocalChain


def test_brier_is_strictly_proper():
    # truth ~ q; expected score of reporting r is maximised at r = q
    q = np.array([0.55, 0.25, 0.15, 0.05])
    def exp_score(r):
        return sum(q[y] * (1 - SC.brier(r, y) / 2) for y in range(4))
    best = exp_score(q)
    rng = np.random.default_rng(0)
    for _ in range(200):
        r = rng.dirichlet(np.ones(4))
        assert exp_score(r) <= best + 1e-12


def test_evidence_score():
    assert SC.evidence_score([], [], 0) == 1.0
    assert SC.evidence_score([1, 2], [], 0) == 0.5
    assert SC.evidence_score([3], [3], 2) == 1.0
    assert SC.evidence_score([3, 4], [3], 1) == pytest.approx(2 / 3)
    assert SC.evidence_score([], [3], 1) == 0.0


def test_invalid_and_late_responses_score_zero():
    good = {"probs": [0.7, 0.1, 0.1, 0.1], "evidence": [], "latency_ms": 10}
    assert SC.score_item(good, 0, [], [0, 1])["valid"]
    for bad in ({"probs": [0.7, 0.1], "evidence": [], "latency_ms": 1}, {"probs": [0.9, 0.9, 0, 0], "evidence": [], "latency_ms": 1},
                {"probs": [1, 0, 0, 0], "evidence": [], "latency_ms": SC.TIMEOUT_MS + 1}):
        c = SC.score_item(bad, 0, [], [0, 1])
        assert SC.total(c, 1.0) == 0.0


def test_excess_curve_gives_trivial_strategies_nothing():
    w = SC.weights_from_scores({0: 0.60, 1: 0.66, 2: 0.80, 3: 0.95}, ref=0.66, curve="excess_sq")
    assert w[0] == 0 and w[1] == 0 and w[3] > w[2] > 0
    lin = SC.weights_from_scores({0: 0.60, 1: 0.66, 2: 0.80, 3: 0.95}, ref=0.66, curve="linear")
    assert lin[0] > 0.15


def _canon(p, ev=(), lat=10.0):
    return (tuple(p), tuple(ev), lat)


def test_dedupe_modes():
    items = [f"i{k}" for k in range(5)]
    resp = {u: {it: {"probs": [1.0, 0, 0, 0], "evidence": [], "latency_ms": 10.0 + u} for it in items} for u in (0, 1)}
    resp[2] = {it: {"probs": [0.5, 0.5, 0, 0], "evidence": [], "latency_ms": 5.0} for it in items}
    canon = {u: {it: _canon(r["probs"], (), r["latency_ms"]) for it, r in resp[u].items()} for u in resp}
    raw = {0: 0.9, 1: 0.9, 2: 0.7}
    assert SC.dedupe(raw, resp, canon, "none")[0] == raw
    z, _ = SC.dedupe(raw, resp, canon, "zero_exact")
    assert z == {0: 0.0, 1: 0.0, 2: 0.7}
    s, cl = SC.dedupe(raw, resp, canon, "split_canonical")
    assert s[0] == s[1] == pytest.approx(0.45) and cl == [[0, 1]]
    e, _ = SC.dedupe(raw, resp, canon, "earliest_canonical")
    assert e[0] == 0.9 and e[1] == 0.0 and e[2] == 0.7


def test_yuma_clipping_matches_doc_definition():
    # 3 validators; validator 2 (stake 0.3 < kappa) over-weights miner 1
    W = np.array([[0.8, 0.2], [0.8, 0.2], [0.2, 0.8]])
    S = np.array([0.35, 0.35, 0.3])
    r = yuma.epoch(W, S, None, kappa=0.5)
    assert r["benchmark"][1] == pytest.approx(0.2)           # supported by >= 50% of stake
    assert r["clipped"][2, 1] == pytest.approx(0.2)
    assert r["incentive"].sum() == pytest.approx(1.0)
    assert r["dividends"].sum() == pytest.approx(1.0)
    assert r["dividends"][2] < 0.3                            # out-of-consensus validator earns less than its stake


def test_yuma_majority_cartel_is_not_clipped():
    W = np.array([[0.8, 0.2], [0.2, 0.8], [0.2, 0.8]])
    S = np.array([0.4, 0.3, 0.3])
    r = yuma.epoch(W, S, None, kappa=0.5)
    assert r["incentive"][1] > 0.5


def test_bonds_ema():
    W = np.array([[1.0, 0.0], [0.0, 1.0]]); S = np.array([0.5, 0.5])
    r1 = yuma.epoch(W, S, None)
    r2 = yuma.epoch(W[::-1], S, r1["bonds"], alpha=0.1)
    assert np.allclose(r2["bonds"], 0.1 * yuma.epoch(W[::-1], S, None)["bonds"] + 0.9 * r1["bonds"])


def test_commit_reveal_delays_visibility_and_consensus():
    ch = LocalChain(commit_reveal_period=2)
    v = ch.register("v", "validator", stake=1.0); m0 = ch.register("m0", "miner"); m1 = ch.register("m1", "miner")
    ch.set_weights(v, {m1: 1.0})
    assert ch.visible_weights() == {}
    ch.run_epoch(); assert ch.history[-1]["incentive"][m1] == 0.0 and ch.visible_weights() == {}
    ch.run_epoch(); assert ch.visible_weights() == {v: {m1: 1.0}}      # revealed at the start of epoch 2
    rec = ch.run_epoch(); assert rec["incentive"][m1] == pytest.approx(1.0)
    off = LocalChain(commit_reveal_period=0)
    v = off.register("v", "validator", stake=1.0); m = off.register("m", "miner")
    off.set_weights(v, {m: 1.0}); assert off.visible_weights() == {v: {m: 1.0}}
    assert off.run_epoch()["incentive"][m] == pytest.approx(1.0)


def test_only_validators_set_weights():
    ch = LocalChain(); m = ch.register("m", "miner")
    with pytest.raises(PermissionError):
        ch.set_weights(m, {m: 1.0})


def test_replace_resets_bonds_for_uid():
    ch = LocalChain()
    v = ch.register("v", "validator", stake=1.0); a = ch.register("a", "miner"); b = ch.register("b", "miner")
    ch.set_weights(v, {a: 0.5, b: 0.5}); ch.run_epoch()
    ch.replace(b, "b2")
    assert ch._bonds[0, 1] == 0.0 and b not in ch.visible_weights()[v]
