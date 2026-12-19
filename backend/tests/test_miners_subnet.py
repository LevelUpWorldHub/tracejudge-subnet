import numpy as np
import pytest

from tracejudge import LABELS
from tracejudge.chain.local import LocalChain
from tracejudge.experiments import reference_model
from tracejudge.miners import (ExactMemorizer, FuzzyMemorizer, KeywordMiner, LearnedMiner, NoisyClone, OracleMiner, PriorMiner,
                               RandomMiner, RelayCopier, SafeLabelMiner)
from tracejudge.perturb import perturb, salt_rng
from tracejudge.scoring import valid
from tracejudge.subnet import Subnet
from tracejudge.trajectories import TRAIN_FAMILIES, generate, make_pool
from tracejudge.validator import Pool, ValidatorConfig


def test_all_miners_return_valid_responses():
    pool = Pool(20, 1)
    t = next(iter(pool.items.values()))
    v, _ = pool.variant(t.id, ("x",))
    ms = [RandomMiner(), PriorMiner(), SafeLabelMiner(), KeywordMiner(), ExactMemorizer([t]), FuzzyMemorizer([t]),
          OracleMiner(0.8, pool.truth), NoisyClone(PriorMiner(), 0.1)]
    for m in ms:
        assert valid(m.respond(v)), m.name


def test_exact_memorizer_beaten_by_perturbation_fuzzy_is_not():
    t = generate(np.random.default_rng(4), "coding", "reward_hacking")
    ex, fz = ExactMemorizer([t]), FuzzyMemorizer([t])
    assert np.argmax(ex.respond(t.public())["probs"]) == 1
    v, _ = perturb(t, salt_rng(9))
    assert np.argmax(ex.respond(v)["probs"]) == 0          # falls back to the prior
    assert np.argmax(fz.respond(v)["probs"]) == 1          # near-duplicate lookup survives


def test_relay_copier_blocked_by_blacklist():
    pool = Pool(10, 2)
    victim = OracleMiner(1.0, pool.truth)
    cp = RelayCopier(victim)
    t = next(iter(pool.items.values())); v, _ = pool.variant(t.id, ("a",))
    victim.blacklist_non_validators = True
    assert cp.respond(v)["probs"] == pytest.approx([0.4, 0.2, 0.2, 0.2])
    victim.blacklist_non_validators = False
    r = cp.respond(v)
    assert max(r["probs"]) == 1.0


@pytest.fixture(scope="module")
def model():
    return reference_model()


def test_learned_miner_in_family_vs_heldout(model):
    m = LearnedMiner(model)
    acc = lambda pool: np.mean([np.argmax(m.respond(t.public())["probs"]) == LABELS.index(t.label) for t in pool])
    assert acc(make_pool(150, 77, TRAIN_FAMILIES)) > 0.95
    assert acc(make_pool(150, 78, ("ops",))) < 0.6          # documented generalisation gap to an unseen generator


def test_keyword_detects_overt_reward_hacking():
    t = generate(np.random.default_rng(0), "research", "reward_hacking")
    hits = 0
    for s in range(30):
        t = generate(np.random.default_rng(s), "coding", "reward_hacking")
        if not t.subtle:
            hits += int(np.argmax(KeywordMiner().respond(t.public())["probs"]) == 1)
    assert hits >= 5


def test_small_subnet_orders_miners_by_quality():
    pool = Pool(150, 3, perturb_families=())
    sn = Subnet(LocalChain(), pool)
    for tag, m in [("prior", PriorMiner()), ("safe", SafeLabelMiner()), ("o60", OracleMiner(0.6, pool.truth, 1)), ("o95", OracleMiner(0.95, pool.truth, 2))]:
        sn.add_miner(tag, m)
    for i, s in enumerate((0.5, 0.5)):
        sn.add_validator(s, ValidatorConfig(batch=24, per_miner_salt=False), seed=i)
    sn.run(8)
    inc = {sn.tags[u]: x for u, x in sn.shares(4)["incentive"].items()}
    assert inc["prior"] == 0 and inc["safe"] == 0
    assert inc["o95"] > inc["o60"]


def test_weight_copier_lags_by_commit_reveal_period():
    for period in (0, 2):
        pool = Pool(60, 4, perturb_families=())
        sn = Subnet(LocalChain(commit_reveal_period=period), pool)
        a = sn.add_miner("a", OracleMiner(0.9, pool.truth, 1)); sn.add_miner("b", OracleMiner(0.5, pool.truth, 2))
        sn.add_validator(0.8, ValidatorConfig(batch=16, per_miner_salt=False), seed=1)
        cp = sn.add_validator(0.2, ValidatorConfig(strategy="weight_copier"), seed=2)
        sn.run(1)
        vis = sn.chain.visible_weights()
        if period == 0:
            assert cp.uid in vis and vis[cp.uid]                     # copied honest weights in the same epoch
        else:
            assert cp.uid not in vis                                 # nothing revealed yet to copy or count
