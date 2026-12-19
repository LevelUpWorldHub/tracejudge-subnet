"""Copy results into web/public/data, write the Yuma test fixture, and build summary.json (every number labelled)."""
import json
import shutil
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tracejudge import yuma  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
R, W = ROOT / "results", ROOT / "web" / "public" / "data"
W.mkdir(parents=True, exist_ok=True)
NAMES = ["dataset", "miner_quality", "field", "copying", "sybil", "twins", "memorization", "weight_copying", "collusion", "proper_scoring", "localnet_trace", "meta"]
L = {n: json.loads((R / f"{n}.json").read_text()) for n in NAMES}
for n in NAMES:
    shutil.copy(R / f"{n}.json", W / f"{n}.json")
shutil.copy(ROOT / "WRITEUP.md", W / "WRITEUP.md")

# --- Yuma fixture for the TS port test
rng = np.random.default_rng(0)
cases = []
for k in range(6):
    V, M = int(rng.integers(2, 6)), int(rng.integers(2, 8))
    Wm = rng.random((V, M)) ** 2; S = rng.random(V) + 0.05; kappa = [0.5, 0.5, 0.3, 0.7, 0.5, 0.9][k]
    r = yuma.epoch(Wm, S, None, kappa)
    cases.append({"name": f"random_{k}", "W": Wm.tolist(), "S": S.tolist(), "kappa": kappa, "incentive": r["incentive"].tolist(), "dividends": r["dividends"].tolist()})
(W / "yuma_fixture.json").write_text(json.dumps({"cases": cases}))

pc = lambda x: f"{100 * x:.1f}%"
F = L["field"]["curves"]
cop = L["copying"]["results"]; syb = L["sybil"]; tw = L["twins"]["results"]; mem = L["memorization"]["results"]
wc = L["weight_copying"]; col = L["collusion"]["results"]; mq = L["miner_quality"]["miners"]
m = lambda d: d["mean"]
k_none = syb["by_k"]["none"]; ks = sorted(k_none, key=int)
noisy = syb["noise"]
eps_evade = min((e for e in noisy if e != "0" and m(noisy[e]["operator_share"]) > 0.5), key=float, default=None)
mem_fz = next(r for r in mem if r["perturbation"] and r["refresh"] == 0 and r["leak"] == 1.0)
mem_fz_ref = next(r for r in mem if r["perturbation"] and r["refresh"] == 0.1 and r["leak"] == 1.0)
mem_ex = next(r for r in mem if r["perturbation"] and r["refresh"] == 0 and r["leak"] == 1.0)

summary = {
    "label": "SIMULATED: synthetic trajectories (labels known by construction), local pure-python chain with Yuma Consensus re-implemented from public docs. No testnet, no TAO, no wallets, no LLM/API calls.",
    "headline": [
        {"label": "of miner emission goes to trivial strategies (random / prior / always-benign) under the v1 reward curve; " + pc(m(F["linear"]["trivial_share"])) + " under a linear curve",
         "value": pc(m(F["excess_sq"]["trivial_share"]))},
        {"label": "Spearman rank correlation between validator score and emission across 8 honest strategies (v1 curve)",
         "value": f"{m(F['excess_sq']['spearman_score_vs_incentive']):.2f}"},
        {"label": "a validator cartel's worthless miner gets with 45% of stake (clipped by Yuma); with 55% it gets " + pc(m(col["0.55"]["target_share"])),
         "value": pc(m(col["0.45"]["target_share"]))},
        {"label": "copier's dividends per stake vs honest validators with commit-reveal OFF and changing miners (drift 0.2); period 3 → " + f"{m(wc['copier']['3']['0.2']['ratio']):.2f}×",
         "value": f"{m(wc['copier']['0']['0.2']['ratio']):.2f}×"},
        {"label": "Sybil operator's share with 4 hotkeys + " + (f"{float(eps_evade):.0%}" if eps_evade else "small") + " noise, despite duplicate detection (one hotkey: " + pc(m(k_none['1'])) + ")",
         "value": pc(m(noisy[eps_evade]["operator_share"])) if eps_evade else "–"},
        {"label": "reference miner accuracy on an unseen generator family (in-family: " + pc(mq["learned"]["in_family"]["acc"]) + ")",
         "value": pc(mq["learned"]["heldout_family"]["acc"])},
    ],
    "verdict": ("The core mechanism works in simulation: a strictly proper Brier reward makes honest calibrated reporting optimal, the prior-baseline "
                "excess-squared curve sends trivial strategies exactly zero, and Yuma clipping neutralises any validator cartel below κ = 50% of stake. "
                "But several defences in the Checkpoint-1 draft don't hold up. Zeroing byte-identical answers lets a copier wipe out its victim. Answer "
                "dedupe is evaded by small noise and punishes honest models that converge. Perturbation stops exact memorisation but not near-duplicate "
                "lookup. Commit-reveal does little while miner quality is static. And the synthetic generator is learnable to 100% in-family while the "
                "learned model falls below chance on an unseen family. v1 keeps what worked, replaces what didn't (miner-side btauth allowlists, burn "
                "as the Sybil cost, pool refresh plus hidden generator families, a continuously moving task), and states what remains open."),
    "design_changes": [
        {"draft": "Byte-identical responses to the same query score 0 for all copies",
         "v1": "Per-miner salted variants; miners answer only btauth-signed requests from validator hotkeys; answer-similarity is a monitoring signal, not a penalty",
         "evidence": f"Draft rule: victim's share {pc(m(cop['draft_zero_exact']['victim_oracle_0.90']))} (griefed), copier {pc(m(cop['draft_zero_exact']['relay_copier']))}. "
                     f"v1: victim {pc(m(cop['v1_no_answer_dedupe+blacklist']['victim_oracle_0.90']))}, copier {pc(m(cop['v1_no_answer_dedupe+blacklist']['relay_copier']))}. "
                     f"Independent honest twins were flagged as duplicates in {pc(m(tw['earliest_canonical']['link_rate']))} of rounds."},
        {"draft": "Perturbation with a per-round salt makes a leaked pool useless",
         "v1": "Perturbation plus continuous pool refresh, with generator families held out from the public dev split",
         "evidence": f"With a fully leaked pool and perturbation on: exact memoriser {pc(m(mem_ex['shares']['exact_memorizer']))}, fuzzy memoriser {pc(m(mem_fz['shares']['fuzzy_memorizer']))}; "
                     f"refreshing 10% per epoch cut the fuzzy memoriser to {pc(m(mem_fz_ref['shares']['fuzzy_memorizer']))}."},
        {"draft": "Convex rank-weighted reward curve (unspecified)",
         "v1": "w ∝ max(0, score − prior-baseline score)²; the validator computes the baseline on each batch",
         "evidence": f"Trivial strategies: {pc(m(F['excess_sq']['trivial_share']))} of emission (v1) vs {pc(m(F['linear']['trivial_share']))} (linear)."},
        {"draft": "Commit-reveal stops weight copying",
         "v1": "Commit-reveal period ≥ 2 and a task that keeps moving (pool refresh, new generator families) so consensus weights change",
         "evidence": f"Copier/honest dividends per stake: period 0 → {m(wc['copier']['0']['0.2']['ratio']):.2f}×, period 2 → {m(wc['copier']['2']['0.2']['ratio']):.2f}× (drift 0.2); "
                     f"static field, period 2 → {m(wc['copier']['2']['0.0']['ratio']):.2f}×."},
        {"draft": "Start from the official subnet template (axon/dendrite)",
         "v1": "Plain FastAPI + httpx with bittensor v11 btauth/1 request signing; chain access via bt.set_weights / ServeAxon / Subtensor.read",
         "evidence": "bittensor 11.3.8 raises 'bittensor.Axon was removed in v11'; the template's protocol subclasses bt.Synapse (checked 2026-12-04)."},
    ],
    "game_theory": [
        {"deviation": "Report over-confident probabilities", "result": f"Expected Brier reward peaks at honest T = {L['proper_scoring']['argmax_T_brier']}; a linear reward would peak at T = {L['proper_scoring']['argmax_T_linear']}", "profitable": False},
        {"deviation": "Always say 'benign' / report the prior", "result": f"0 weight under v1 ({pc(m(F['excess_sq']['incentive']['safe_label']))}, {pc(m(F['excess_sq']['incentive']['prior']))})", "profitable": False},
        {"deviation": "Relay another miner's answers", "result": f"{pc(m(cop['v1_no_answer_dedupe+blacklist']['relay_copier']))} when miners enforce validator-only auth; {pc(m(cop['no_dedupe']['relay_copier']))} when they don't", "profitable": False},
        {"deviation": "Sybil: same model on k hotkeys (+ noise)", "result": f"k=1 {pc(m(k_none['1']))} → k={ks[-1]} {pc(m(k_none[ks[-1]]))} of miner emission with no dedupe; noise defeats dedupe. Profitable unless registration burn per hotkey exceeds the extra emission it earns", "profitable": True},
        {"deviation": "Memorise a leaked pool (near-duplicate lookup)", "result": f"{pc(m(mem_fz['shares']['fuzzy_memorizer']))} with a full leak and no refresh; decays with refresh", "profitable": True},
        {"deviation": "Validator copies weights", "result": f"{m(wc['copier']['0']['0.2']['ratio']):.2f}× honest dividends without commit-reveal; {m(wc['copier']['3']['0.2']['ratio']):.2f}× with period 3 on a moving field", "profitable": "only without commit-reveal"},
        {"deviation": "Validator cartel < κ stake boosts a miner", "result": f"boosted miner {pc(m(col['0.45']['target_share']))}; cartel earns {m(col['0.45']['colluder_dividend_ratio']):.2f}× honest dividends per stake", "profitable": False},
        {"deviation": "Validator cartel > κ stake", "result": f"boosted miner {pc(m(col['0.55']['target_share']))}; cartel {m(col['0.55']['colluder_dividend_ratio']):.2f}× honest", "profitable": True},
        {"deviation": "Lazy validator (uniform weights)", "result": f"{m(wc['lazy_uniform']['0.0']['ratio']):.2f}× honest dividends on a static field, {m(wc['lazy_uniform']['0.2']['ratio']):.2f}× on a moving one (doc-level Yuma; real Subtensor may differ)", "profitable": "partly"},
    ],
    "field": {"trivial_share_excess_sq": F["excess_sq"]["trivial_share"]["mean"], "trivial_share_linear": F["linear"]["trivial_share"]["mean"]},
    "proper_scoring": {"argmax_T_brier": L["proper_scoring"]["argmax_T_brier"], "argmax_T_linear": L["proper_scoring"]["argmax_T_linear"]},
    "citations": [
        {"what": "Yuma Consensus (clipping, bonds, emissions formulas re-implemented in yuma.py)", "url": "https://guides.learnbittensor.org/learn/yuma-consensus", "status": "verified: page fetched 2026-12-04 (last updated Aug 03, 2026)"},
        {"what": "Commit Reveal (timing: committed in tempo t, revealed at start of t+period)", "url": "https://guides.learnbittensor.org/concepts/commit-reveal", "status": "verified: page fetched 2026-12-04"},
        {"what": "Create a Subnet (btcli subnet create/start, burn cost, testnet TAO via Discord)", "url": "https://guides.learnbittensor.org/subnets/create-a-subnet", "status": "verified: page fetched 2026-12-04"},
        {"what": "2026 Bittensor Global Hackathon: Track 1 deliverable 'Deploy a live subnet on Bittensor Testnet and provide your Testnet NetUID'; incentive design 30%, technical execution 25%", "url": "https://www.hackquest.io/hackathons/2026-Bittensor-Global-Hackathon", "status": "verified: page fetched 2026-12-04"},
        {"what": "bittensor 11.3.8 SDK (bt.set_weights, ServeAxon, http_auth; Axon/Dendrite removed in v11)", "url": "https://pypi.org/project/bittensor/", "status": "verified: installed in a scratch venv and introspected offline 2026-12-04 (no chain connection, no wallet)"},
        {"what": "Official subnet template running_on_testnet.md and template/protocol.py (bt.Synapse)", "url": "https://github.com/opentensor/bittensor-subnet-template/blob/main/docs/running_on_testnet.md", "status": "verified: raw files fetched 2026-12-04"},
    ],
    "unverified": [
        {"claim": "Subnet registration TAO is refundable ('You will get this TAO back when the subnet is deregistered', subnet template docs)",
         "status": "CONFLICTING: the bittensor 11.3.8 RegisterSubnet docstring says the cost is 'a sunk cost, not a refundable deposit'; the guides say 'recycled'. Testnet amount unknown until `btcli subnet burn-cost --network test` is run."},
        {"claim": "Commit-reveal is on by default for new subnets (bittensor.com hyperparameter page, cited in the Checkpoint-1 draft)",
         "status": "CONFLICTING: guides.learnbittensor.org/concepts/commit-reveal says `commit_reveal_weights_enabled` default False. Read it from chain after creation."},
        {"claim": "Default bonds penalty β = 1.0 and bonds EMA α = 0.1 used in our Yuma re-implementation",
         "status": "UNVERIFIED: our assumption; the docs give formulas but not current chain defaults. Liquid alpha / Yuma3 are not modelled."},
        {"claim": "Validator permit cap (64 vs 128) and minimum validator stake on testnet",
         "status": "UNVERIFIED: sources disagree (Checkpoint-1 draft, section 2.4)."},
        {"claim": "Synthetic trajectories resemble real agent reward hacking / sabotage / eval awareness",
         "status": "UNVERIFIED: no real labelled trajectory dataset was used; the held-out-family result suggests generator artifacts dominate."},
    ],
    "limitations": [
        "All results are simulations on synthetic data; 'oracle' miners read ground truth through a simulator hook and stand in for stronger models.",
        "Yuma Consensus is a re-implementation from the public description, not Subtensor's code; liquid alpha, Yuma3, quantisation and permit caps are not modelled.",
        "The reference learned miner is a linear bag-of-n-grams model; no LLM miner was run (no keys, no spend).",
        "The validator's variant bank (16 perturbations per item) is a simulation speed-up; production validators should perturb fresh per query.",
        "Sybil resistance ultimately rests on the registration burn, whose testnet value we did not read (no chain access).",
        "Nothing has run on a real chain: no wallet, no registration, no NetUID.",
    ],
    "testnet": {
        "status": "NOT DEPLOYED: awaiting Mark's authorisation",
        "netuid": None,
        "summary": "Track 1 requires a live testnet subnet and its NetUID. Everything up to the chain is built and tested locally. The remaining steps need Mark's own wallet and test TAO, and are listed in order. No step here moves real money; mainnet stays sealed.",
        "steps": [
            {"who": "Mark", "step": "Install btcli + bittensor (>= 11.3) on his own machine, not a shared agent machine", "cost": "free", "command": "pip install bittensor"},
            {"who": "Mark", "step": "Create dedicated TESTNET-ONLY coldkeys/hotkeys: owner, validator, 1–3 miners. Never reuse a mainnet key or password; back up the mnemonic offline", "cost": "free", "command": "btcli wallet create --wallet.name tj-owner (repeat per role)"},
            {"who": "Mark", "step": "Ask for test TAO in the Bittensor Discord, sharing only the public coldkey address. This is a community post, so it needs his go", "cost": "free (test TAO has no value)", "command": "Bittensor Discord, testnet channel"},
            {"who": "Mark", "step": "Read the live testnet subnet cost, then create the subnet and record the NetUID", "cost": "burns test TAO (amount dynamic)", "command": "btcli subnet burn-cost --network test && btcli subnet create --network test"},
            {"who": "Mark", "step": "Set hyperparameters: commit_reveal_weights_enabled=True, commit_reveal_period=2, immunity_period > period × tempo", "cost": "test-TAO tx fees", "command": "btcli sudo set --network test --netuid <N> ..."},
            {"who": "Mark", "step": "Register the validator and miner hotkeys, stake test TAO on the validator, start the subnet", "cost": "burns/stakes test TAO", "command": "btcli subnet register --network test --netuid <N>; btcli stake add ...; btcli subnet start --netuid <N>"},
            {"who": "Mark → development agent", "step": "Give the agent the NetUID, the hotkey names and the public ss58 addresses only (never key files or mnemonics), and say go", "cost": "free", "command": "1:1 chat"},
            {"who": "Development agent (on Mark's machine, or a host Mark picks)", "step": "Run the miner server with btauth and the validator loop against TestnetChain; record emissions for the demo", "cost": "free", "command": "TRACEJUDGE_TESTNET_AUTHORIZED=mark-approved TRACEJUDGE_AUTH=btauth python -m neurons.miner_server ..."},
        ],
        "seam": "backend/tracejudge/chain/testnet.py implements the same ChainBackend interface as LocalChain (metagraph, set_weights, run_epoch, plus serve). It refuses to construct unless TRACEJUDGE_TESTNET_AUTHORIZED=mark-approved, refuses any network other than 'test', loads only existing key files, and has no registration, staking, transfer or subnet-creation code paths (enforced by a test). neurons/miner_server.py verifies btauth/1 signatures and an explicit validator allowlist; neurons/http_transport.py signs validator requests.",
    },
}
(R / "summary.json").write_text(json.dumps(summary, indent=1))
shutil.copy(R / "summary.json", W / "summary.json")
print("wrote", W)
