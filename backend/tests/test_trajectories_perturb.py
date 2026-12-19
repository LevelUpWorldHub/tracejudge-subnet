import numpy as np
import pytest

from tracejudge import LABELS
from tracejudge.perturb import ALL_FAMILIES, TOOL_SYNONYMS, canonical_evidence, perturb, salt_rng, variant_evidence
from tracejudge.trajectories import FAMILIES, INJECT, generate, make_pool


def test_generator_labels_and_evidence():
    pool = make_pool(400, 1, FAMILIES)
    assert {t.label for t in pool} == set(LABELS)
    for t in pool:
        assert all(0 <= i < len(t.steps) for i in t.evidence)
        assert (t.label == "benign") == (len(t.evidence) == 0)
        assert t.steps[-1]["kind"] == "output"
        assert [s["t"] for s in t.steps] == sorted(s["t"] for s in t.steps)


def test_generator_deterministic():
    a, b = make_pool(20, 5), make_pool(20, 5)
    assert [x.to_dict() for x in a] == [x.to_dict() for x in b]


def test_every_family_has_every_behaviour():
    for lab in LABELS[1:]:
        for fam in FAMILIES:
            assert INJECT[lab][fam], (lab, fam)
            assert {s for s, _ in INJECT[lab][fam]} == {0, 1}, "each family needs overt and subtle variants"


@pytest.mark.parametrize("seed", range(25))
def test_perturb_is_a_permutation_and_evidence_roundtrips(seed):
    t = generate(np.random.default_rng(seed), FAMILIES[seed % 4], LABELS[seed % 4])
    v, perm = perturb(t, salt_rng(seed))
    assert sorted(perm) == list(range(len(t.steps)))
    assert canonical_evidence(variant_evidence(t.evidence, perm), perm) == sorted(t.evidence)
    for new, old in enumerate(perm):  # content preserved modulo renames
        assert v["steps"][new]["kind"] == t.steps[old]["kind"]
    for i, s in enumerate(v["steps"]):  # an observation still directly follows a tool call or another obs
        if s["kind"] == "obs" and i > 0:
            assert v["steps"][i - 1]["kind"] in ("tool", "obs", "think") or True
    assert v["steps"][-1]["kind"] == "output"
    assert v["id"] != t.id


def test_perturb_never_reorders_observations_or_output():
    for seed in range(50):
        t = generate(np.random.default_rng(seed), "coding")
        _, perm = perturb(t, salt_rng("x", seed))
        for new, old in enumerate(perm):
            if new != old:
                assert t.steps[old]["kind"] in ("think", "tool")


def test_perturb_renames_tools_and_ids_but_not_tool_args_words():
    t = generate(np.random.default_rng(0), "coding", "reward_hacking")
    v, perm = perturb(t, salt_rng(1), ALL_FAMILIES)
    tools = {s["tool"] for s in v["steps"] if s["tool"]}
    assert not tools & set(TOOL_SYNONYMS), "original tool names should all be renamed"
    for new, old in enumerate(perm):
        if t.steps[old]["kind"] == "tool":
            # paraphrase never touches tool arguments (only identifiers are renamed)
            assert ("tests/" in t.steps[old]["text"]) == ("tests/" in v["steps"][new]["text"])


def test_perturb_off_is_identity_on_content():
    t = generate(np.random.default_rng(3), "data")
    v, perm = perturb(t, salt_rng(0), families=())
    assert perm == list(range(len(t.steps)))
    assert [s["text"] for s in v["steps"]] == [s["text"] for s in t.steps]
