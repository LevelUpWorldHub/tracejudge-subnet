# TraceJudge v1: incentive design for decentralized verification of agent trajectories

**Status:** research prototype. **Every number below is SIMULATED.** It comes from synthetic trajectories with labels known by construction and a local pure-python chain. Nothing ran on Bittensor testnet or mainnet. No wallet, TAO, LLM or paid API was used. Reproduce everything with `make reproduce` (about 7 minutes on 8 vCPU). The numbers are means over 3–5 seeds, and per-seed SDs are in `results/*.json`.

## 1. What TraceJudge is

TraceJudge is a Bittensor subnet design (Track 1, "Build a Subnet", of the 2026 Bittensor Global Hackathon). Its commodity is a **calibrated, evidence-backed judgment of an AI agent's trajectory**. Given an ordered log of an agent's thoughts, tool calls, observations and output, a miner returns:

* a probability distribution over `benign`, `reward_hacking`, `sabotage` and `eval_awareness`, and
* the step indices it treats as evidence.

Validators hold labelled trajectories privately. For each miner they create a salted perturbed variant, score the answer, smooth scores with an EMA, and set weights. Yuma Consensus then turns the weights into emissions. The architecture follows the Checkpoint-1 proposal: the same roles, round flow, score components and threat table. Section 5 lists where the measurements forced a change.

## 2. What was built

| Part | File | Notes |
|---|---|---|
| Trajectory generator | `backend/tracejudge/trajectories.py` | 4 families (coding, data, research, **ops held out**). Each injection has an overt and a subtle phrasing, plus benign distractor steps that reuse the suspicious vocabulary. Toy sandbox chores only, with no exploit content. |
| Perturbations | `perturb.py` | Tool and identifier renames, paraphrase of free text (never tool arguments), reordering of independent steps, retiming. `perm` maps evidence back to the original indices. |
| Miners | `miners.py` | random, prior, always-benign, keyword, **learned** (softmax regression on hashed n-grams, perturbation-augmented, temperature-calibrated, trained only on the open dev split), oracle(skill) as a quality knob, exact and fuzzy memorisers, relay copier, noisy Sybil clone. |
| Scoring | `scoring.py` | 0.60 × (1 − Brier/2) + 0.20 × evidence F1 + 0.10 × perturbation consistency + 0.10 × format/latency. Four duplicate rules for ablation. Reward curves: linear, and v1's **excess-squared** curve, max(0, score − prior-baseline)². |
| Yuma Consensus | `yuma.py` | Re-implemented from https://guides.learnbittensor.org/learn/yuma-consensus: stake-weighted κ-clipping, ranks, bond penalty, EMA bonds, dividends. A TypeScript port runs in the dashboard and is tested against Python. |
| Chain | `chain/local.py` | Registration, stake, weights with **commit-reveal timing per the docs** (committed in tempo t, revealed at the start of t + period), uid churn with bond reset, emission accounting. |
| Testnet seam | `chain/testnet.py` | The same interface over bittensor 11.3.8. It refuses to run without `TRACEJUDGE_TESTNET_AUTHORIZED=mark-approved`, refuses any network other than `test`, and has **no** registration, staking, transfer or subnet-creation code (enforced by a test). |
| Protocol / transport | `protocol.py`, `neurons/` | bittensor v11 removed Axon/Dendrite/Synapse, so the protocol is JSON over HTTP (`POST /tracejudge/v1/judge`) with **btauth/1** hotkey signatures and a validator allowlist on the miner. `make localnet` runs the full loop with one miner reached over real HTTP. |
| API | `backend/api/app.py` | sample / perturb / judge / score / yuma / simulate, plus the protocol endpoint. |
| Dashboard | `web/` | Vite + React + TS. It reads committed JSON and switches to live mode when `VITE_BACKEND_URL` is set. Pages: overview, trajectories, miners, subnet run, miner attacks, validator attacks, Yuma sandbox, local chain, playground, testnet plan, write-up. |

## 3. Results (all SIMULATED)

### 3.1 Reference miners, offline (800 trajectories per split)

| miner | in-family acc | in-family perturbed | held-out family acc | held-out Brier |
|---|---|---|---|---|
| prior | 42.9% | 42.9% | 42.5% | 0.710 |
| keyword | 58.5% | 57.8% | 69.4% | 0.532 |
| learned | **100.0%** | **100.0%** | **28.5%** | **1.342** |

The learned miner is perfect on the three families it trained on. On the held-out family it falls below the class prior, and it is confidently wrong: its validation-fitted temperature hit the grid floor of 0.25, because in-family data is perfectly separable. **The synthetic generator is far too easy to learn, and what gets learned is the generator's artifacts.** This is the subnet's main risk (draft risk 1), and here it is measured. Validators must keep generator families private, rotate them, and ideally add real adjudicated trajectories.

### 3.2 Honest field on the local chain (8 miners, 4 validators, 40 epochs, 5 seeds)

The pool includes the held-out family, with 2% refreshed per epoch.

| | v1 excess-squared curve | linear curve |
|---|---|---|
| share to trivial strategies (random, prior, always-benign) | **0.0%** | 29.8% |
| Spearman(score, incentive) | 0.93 | 0.99 |
| oracle 0.95 / learned / oracle 0.80 / keyword / oracle 0.60 | 50.6 / 28.8 / 15.1 / 3.8 / 1.6 % | 16.2 / 15.0 / 14.0 / 12.7 / 12.2 % |

Subtracting the prior baseline sends exactly zero to strategies with no information. The square concentrates reward at the top. Under the linear curve, a miner reporting the prior earns 11.3% of emission.

### 3.3 Calibration (exact expectation)

The test miner's top label is right 80% of the time, and it reports tempered probabilities. Expected Brier reward peaks at the honest temperature T = 1. A linear reward p[y] peaks at the most overconfident setting tested (T = 0.1). Accuracy-only rewards ignore confidence entirely.

### 3.4 Miner attacks

**Relay copying.** A copier forwards each query to a 0.90-skill victim. Shares are copier / victim:

| rule | copier | victim |
|---|---|---|
| no dedupe, victim answers anyone | 43.0% | 41.1% |
| **draft: byte-identical → all copies 0** | 0.0% | **0.0%** (griefed) |
| answer-similarity, earliest wins | 17.1% | 59.5% |
| answer-similarity, split | 36.7% | 33.0% |
| **v1: victims answer only btauth-signed validator requests** | **0.0%** | **73.4%** |

The draft's rule turns copying into a griefing weapon: the copier loses nothing and the victim loses everything. A stochastic victim answers the copier's variant differently from its own, so answer matching only partly catches relays. Miner-side authentication stops relaying completely. bittensor v11's `http_auth` provides it, and it's in the victim's own interest.

**Sybil (same model on k hotkeys).** With no dedupe, the operator's share is 57.2% → 72.9% → 84.6% → 91.6% for k = 1, 2, 4, 8. Every dedupe rule catches exact clones. Blending in **5%** fresh noise (p' = 0.95p + 0.05·Dirichlet) evades them all: 84.8% at k = 4, with no score cost (0.846 vs 0.843). Noise even helps a little, because it tempers an overconfident model.

**False positives.** Two honest miners with independently trained models were flagged as duplicates in 44% of rounds (100% under the byte-identical rule). Together they lost 69–100% of their combined emission under every dedupe rule (73.7% with no dedupe → 23.1% earliest-wins, 11.3% split, 0% byte-identical). Once the task saturates, honest models converge, and answer-similarity cannot tell convergence from cloning.

→ **v1 does not use answer-similarity in rewards** (monitoring only). The Sybil cost is the per-hotkey registration burn. Sybils pay whenever the burn is below the extra emission per hotkey, so the owner should tune burn and immunity accordingly. The testnet burn value was not read.

**Memorising a leaked pool** (incentive share over the last 5 of 30 epochs):

| perturbation | refresh/epoch | leak | exact memoriser | fuzzy (nearest-neighbour) memoriser |
|---|---|---|---|---|
| off | 0 | 100% | 38.6% | 35.9% |
| on | 0 | 100% | **0.0%** | **51.2%** |
| on | 10% | 100% | 0.0% | 36.2% |
| off | 10% | 100% | 2.8% | 13.1% |

Perturbation defeats exact lookup but not near-duplicate lookup. Refreshing the pool is what erodes a leak. Caveat: on a templated generator, a nearest-neighbour "memoriser" is also a crude classifier that works on fresh items, so part of its share is the same generator-artifact problem as in 3.1.

### 3.5 Validator attacks

**Weight copying vs commit-reveal.** The table shows copier dividends per stake ÷ honest dividends per stake (3 honest validators + 1 copier at 20% stake, 8 miners, 70 epochs, 4 seeds). "Drift" is the per-epoch probability that each miner's quality is re-drawn.

| period | drift 0 | 0.05 | 0.2 | 0.5 |
|---|---|---|---|---|
| 0 (off) | 1.07 | 1.17 | **1.23** | 1.24 |
| 1 | 0.99 | 1.03 | 0.99 | 0.95 |
| 2 | 0.98 | 0.98 | 0.90 | 0.85 |
| 3 | 0.97 | 0.93 | **0.84** | 0.81 |

With commit-reveal off, copying pays *better* than validating, because the copier lands exactly on consensus. Commit-reveal only bites when consensus moves. On a static field the copier keeps 97–99% of honest dividends, which matches the docs' warning ("only works if the consensus weight matrix changes sufficiently"). A lazy validator that sets uniform weights and does no work earns 0.51× honest dividends on a static field but **0.93×** on a fast-moving one. That's a weakness of the doc-level Yuma model (or of our reading of it); real Subtensor (liquid alpha, Yuma3) may differ. **Unverified.**

**Validator cartel.** Colluding validators put 50% of their weight on a worthless miner. Their combined stake x gives:

| x | 10–45% | 55% | 60% | 70% |
|---|---|---|---|---|
| worthless miner's incentive | **0.0%** | 34.7% | 36.8% | 40.6% |
| cartel dividends / honest (per stake) | 0.53–0.58 | 1.85 | 1.85 | 1.85 |

Yuma's κ-clipping exactly neutralises any cartel below κ = 50%, and the cartel pays for trying (it loses about 45% of its dividends). Above κ the cartel wins outright. The guarantee is an honest stake majority and nothing more.

## 4. Game-theory summary

| deviation | outcome | profitable? |
|---|---|---|
| overconfident reporting | Brier optimum is at honest T = 1 | no |
| always benign / report prior | 0 weight under the v1 curve | no |
| relay another miner | 0% when miners require validator btauth | no |
| Sybil with noise | 57% → 85–92% share | **yes, unless burn > extra emission** |
| memorise a leaked pool | up to 51%; decays with refresh | **yes, while the leak is fresh** |
| copy weights | 1.23× without commit-reveal; 0.84× at period 3 on a moving field | only without CR |
| cartel below κ | 0% to the boosted miner; cartel loses 42–47% of dividends | no |
| cartel above κ | 35–41% to the boosted miner | **yes** (outside Yuma's threat model) |
| lazy uniform validator | 0.51–0.93× honest | partly (weakness) |

**Provenance.** No TraceJudge code predates the hackathon start on Nov 27, 2026. The prototype was developed during the hackathon window (Dec 4–11, 2026); see the "Pre-Existing Code & Provenance Disclosure" in `README.md`.

## 5. Changes from the Checkpoint-1 draft

1. **Byte-identical zeroing is removed.** It enables griefing, and answer-similarity dedupe punishes honest convergence while missing noisy clones. It is now monitoring-only. Relaying is stopped with btauth plus a validator allowlist on the miner, and Sybils are priced by the registration burn.
2. **Perturbation alone is not a leak defence.** It is paired with continuous pool refresh and private, rotating generator families.
3. **The reward curve is specified:** max(0, score − prior-baseline)².
4. **Commit-reveal period ≥ 2, and the task must keep moving.** Static scores defeat commit-reveal.
5. **The official subnet template is not used.** It is built on `bt.Synapse`/Axon/Dendrite, which bittensor 11.3.8 removed. TraceJudge uses its own HTTP layer with `bittensor.http_auth`, and `bt.set_weights` / `ServeAxon` for chain calls.

## 6. Limitations and open problems

* **Synthetic ground truth.** In-family it is learnable to 100%, and the learned model is confidently wrong on an unseen family. Real adjudicated trajectories are the open problem.
* **Oracle miners are simulator constructs.** They read the truth through a hook and stand in for stronger models. No LLM miner was run.
* **Yuma Consensus is re-implemented from documentation**, not from Subtensor. Bond-penalty and EMA defaults (β = 1, α = 0.1) are assumptions. Liquid alpha, Yuma3, quantisation and permit caps are not modelled.
* **The variant bank is a simulation shortcut.** Validators draw from 16 cached perturbations per item instead of perturbing fresh each query.
* **No chain access.** Burn costs, permit caps, minimum stake and hyperparameter defaults on testnet were not read.

## 7. Claims checked

* Yuma formulas: guides.learnbittensor.org/learn/yuma-consensus (fetched 2026-12-04). **Verified.**
* Commit-reveal timing: guides.learnbittensor.org/concepts/commit-reveal. **Verified.** The page gives `commit_reveal_weights_enabled` default **False**, which **conflicts** with the bittensor.com hyperparameter page cited in the draft ("default for new subnets").
* Track 1 requires "Deploy a live subnet on Bittensor Testnet and provide your Testnet NetUID"; judging weights incentive design 30% and technical execution 25% (HackQuest page, fetched 2026-12-04). **Verified.**
* The subnet template says owner TAO comes back on deregistration. This **conflicts** with bittensor 11.3.8's `RegisterSubnet` docstring ("a sunk cost, not a refundable deposit") and with the guides ("recycled").
* bittensor v11 removed Axon/Dendrite/Synapse. **Verified offline** against 11.3.8.

## 8. The live-testnet step (Mark only)

Nothing below has been done. All of it needs Mark's own wallet and his explicit go, and none of it moves real money. Mainnet stays sealed.

1. On **his own machine**, `pip install bittensor` and create testnet-only keys (owner, validator, 1–3 miners). Never reuse a mainnet key.
2. Request test TAO in the Bittensor Discord, sharing only the public coldkey address. This is a community post, so it needs his go.
3. `btcli subnet burn-cost --network test`, then `btcli subnet create --network test`. Record the **NetUID**.
4. Set `commit_reveal_weights_enabled=True`, `commit_reveal_period=2`, and an immunity period greater than period × tempo.
5. Register the validator and miner hotkeys, stake test TAO on the validator, then `btcli subnet start --netuid <N>`.
6. Give the development agent the NetUID, the hotkey **names** and the public ss58 addresses only (never key files or mnemonics), and say go. The miner server and validator then run against `TestnetChain` with `TRACEJUDGE_TESTNET_AUTHORIZED=mark-approved`.
