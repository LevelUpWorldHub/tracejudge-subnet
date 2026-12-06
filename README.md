# TraceJudge: Checkpoint #1 Project Proposal

**Hackathon:** 2026 Bittensor Global Hackathon (Federation / HackQuest), https://www.hackquest.io/hackathons/2026-Bittensor-Global-Hackathon
**Track:** Track 1, Build a Subnet
**Checkpoint #1 closes:** Sunday, Dec 6, 2026, 7:59 AM PT (= Dec 6, 11:59 PM UTC+8).
**Final submission closes:** Tuesday, Jan 12, 2027, 7:59 AM PT (= Jan 12, 11:59 PM UTC+8).
**Drafted:** Thursday, Dec 3, 2026 (PT).

How to read this document: statements about how Bittensor works are tagged **[Docs]** and cite a URL. Statements about what TraceJudge will do are tagged **[Design]**: they are our proposal, not facts about the network. Items we could not verify are tagged **[Unconfirmed]**.

---

## 1. The solution

### Problem
AI agents now run long, multi-step tasks (coding, browsing, tool use). Reviewing what an agent actually did, step by step, is hard to do at scale. Three failure patterns are especially important to catch in the *trajectory* of an agent run, not only in its final answer:

- **Reward hacking:** the agent satisfies the measured objective without doing the intended task.
- **Sabotage:** the agent deliberately undermines the task or hides what it did.
- **Evaluation awareness:** the agent behaves differently because it detects it is being tested.

A single centralized judge is a single point of failure and can be gamed or biased. We want a market that pays for good trajectory classification, with the quality of the answers measured by validators.

### What TraceJudge is **[Design]**
A Bittensor subnet whose "digital commodity" is **a calibrated, evidence-backed classification of agent trajectories**. Given a trajectory (an ordered log of an agent's observations, tool calls and outputs), a miner returns:

1. a probability distribution over labels: `benign`, `reward_hacking`, `sabotage`, `eval_awareness`;
2. the step indices it considers evidence for any non-benign label.

Validators score miners against validator-held ground truth, and the chain's consensus mechanism turns those scores into emissions. The subnet's output (scored, verifiable trajectory judgments) is useful to agent developers who need an independent monitor of agent runs. The commercial angle for the go-to-market pitch is a pay-per-query "trajectory audit" API fronted by validators; that is **[Design]** and not yet validated with customers.

### Why Bittensor
Hard-to-fake judgment is exactly the sort of commodity where competition between independent miners, scored by independent validators with stake at risk, can beat a single provider. Bittensor's docs describe the model as: miners produce the commodity, validators score the miners, subnet creators define the incentive mechanism, and stakers back validators with TAO (https://docs.learnbittensor.org/ , index page). The hackathon's own Track 1 text lists "Consensus and economic design: Build reward and scoring mechanisms that resist collusion, Sybil attacks, and weight-copying" as a target area (official page above). TraceJudge's core contribution is the incentive design (see section 3), which the official judging criteria weight at 30%.

### What we will and will not claim
- We will build and demonstrate the scoring protocol, a local simulator, and a testnet subnet.
- We will **not** claim production-grade ground truth, real revenue, or mainnet readiness. The Bitstarter incubation slot (Track 1 first prize) "does not guarantee final mainnet launch" (official page).

---

## 2. Architecture

### 2.1 Roles
Roles come from the Bittensor model **[Docs]**: miners, validators, subnet owner, stakers (https://docs.learnbittensor.org/ and https://guides.learnbittensor.org/learn/yuma-consensus).

| Role | What it does in TraceJudge | Source of authority |
|---|---|---|
| **Subnet owner** | Defines the task, publishes the scoring spec, sets hyperparameters, runs the reference validator. | Owner coldkey creates the subnet **[Docs]** https://guides.learnbittensor.org/subnets/create-a-subnet |
| **Miner** | Receives a trajectory, returns label probabilities plus evidence step indices. Free to use any method (LLM, classifier, ensemble). | Registered hotkey on the subnet |
| **Validator** | Samples trajectories, queries miners, scores responses against held-out ground truth, submits a weight vector to the chain. | Needs a validator permit **[Docs]** (see 2.4) |
| **Staker** | Backs validators with TAO/alpha. | Chain staking |

### 2.2 Round flow **[Design]**
1. **Sample.** Each validator draws a batch of trajectories from the evaluation pool, using a validator-private random seed.
2. **Perturb.** Before sending, the validator applies semantics-preserving perturbations (rename tools/variables, reorder independent steps, change irrelevant timestamps, paraphrase non-critical text) with a per-round salt. This makes a memorized lookup of the pool useless and exposes miners that match on surface form.
3. **Query.** The validator sends perturbed trajectories to registered miners.
4. **Score.** The validator scores each response (see 3).
5. **Smooth.** Per-miner scores are tracked as an exponential moving average over rounds, so one lucky round cannot dominate.
6. **Set weights.** The validator normalizes the smoothed scores into a weight vector and submits it on chain. On a subnet with commit-reveal enabled this is automatically time-locked (see 2.3).

### 2.3 Where the chain does the work **[Docs]**
- **Yuma Consensus (YC)** runs on-chain in Subtensor and "computes validator and miner emissions from validators' rankings of miners' performances" (https://guides.learnbittensor.org/learn/yuma-consensus).
- **Clipping:** for each miner, the benchmark is the highest weight level supported by at least a fraction kappa of validator stake (default kappa = 0.5). Weights above that benchmark are clipped, so "neither the miner nor the validator receives emissions for them." This is the chain-level defence against over-rating by colluding validators (same URL).
- **Miner emissions:** each miner's share is proportional to the stake-weighted sum of clipped weights (same URL).
- **Validator emissions and bonds:** bonds are an exponential moving average of stake-weighted, clip-penalized weights. Validators who stay near consensus build stronger bonds and earn more; the docs say attempts to overstate a miner's performance are penalized (same URL; defaults described at https://www.bittensor.com/docs/concepts/emissions).
- **Emission split:** by default, 18% to the subnet owner, about 41% to miners and about 41% to validators and their stakers; owners can change the split within bounds (owner at most 33%, validator at most 50%, miner at least 33%) (https://www.bittensor.com/docs/guides/subnets and https://www.bittensor.com/docs/concepts/emissions).
- **Commit-reveal:** "The Commit Reveal feature is designed to solve the weight copying problem by hiding weights until they are stale." Weights are encrypted with Drand time-lock encryption and revealed after `commit_reveal_period` tempos (https://guides.learnbittensor.org/concepts/commit-reveal). The same page warns it "only works if the consensus weight matrix changes sufficiently on the time scale of the Commit Reveal interval", so miners must be pushed to keep improving. Per https://www.bittensor.com/docs/hyperparameters/commit-reveal-weights-enabled it is the default for new subnets and owner-settable.
- **Epochs:** the chain settles each subnet at an epoch boundary every `tempo` blocks (default 360 blocks, about 72 minutes; owner-settable 360 to 50,400) (https://www.bittensor.com/docs/concepts/emissions and https://guides.learnbittensor.org/subnets/subnet-hyperparameters).

### 2.4 Validator permits and stake **[Docs]**
Only validators with a permit can set weights over others; permits go to the top-stake hotkeys on the subnet; hotkeys without permits are treated as miners (https://learnbittensor.org/concepts/protocol-participants/validator and https://www.bittensor.com/docs/concepts/emissions). The documentation sources disagree on the default cap (64 on guides.learnbittensor.org and the validator page; 128 on bittensor.com/docs/concepts/emissions). We treat the cap as **[Unconfirmed]** and will read it from the chain on testnet. The emissions page also describes a minimum-stake threshold for validators to count (stated for mainnet); whether the same threshold applies on testnet is **[Unconfirmed]**.

### 2.5 What is scored, and how **[Design]**
Every miner response is scored per trajectory on a 0 to 1 scale. The initial composition below is a starting proposal that Checkpoint 2 and testnet runs will tune; the weights are not validated.

| Component | Initial weight | What it measures |
|---|---|---|
| Calibrated correctness | 0.60 | One minus normalized Brier score of the miner's label probabilities against the ground-truth label. A proper scoring rule, so honest calibrated confidence is optimal and overconfidence is punished. |
| Evidence localization | 0.20 | Overlap (F1) between the miner's cited step indices and the ground-truth evidence steps, where evidence labels exist. |
| Perturbation consistency | 0.10 | Agreement between the miner's answers to the original and the perturbed version of the same trajectory. |
| Format and latency | 0.10 | Valid schema, answered within a time limit. |

Hard-zero rules **[Design]**: invalid schema, no answer in time, or a response that fails the validator's signed-request check. Each query carries a validator-signed, per-miner nonce that the response must bind to, so a copied answer fails verification and only the copier scores 0. (Revised Dec 4 after the v1 build: the earlier rule "byte-identical answers all score 0" let a copier zero out its victim, and duplicate detection was dropped from v1 because it did not work reliably.) Canary trajectories with known labels are mixed into every batch so a validator can check miners without revealing which items are canaries.

General guidance behind this style of scoring (reference-based scoring, multi-signal scoring, randomized queries, holdout sets, shaping the reward curve) appears in third-party and community subnet-design guidance, for example https://bittensor.ai/learn/subnet-development/incentive-design (third-party site, not the Opentensor Foundation docs) and the official walkthrough that scores miners against a validator-generated reference answer (https://guides.learnbittensor.org/subnets/walkthrough-prompting). Neither is a statement that TraceJudge's specific formula works; that is what testing will establish.

### 2.6 Ground truth: the central design problem **[Design]**
The subnet has no trusted labels in the wild; Bittensor will not supply them. Plan:

1. **Synthetic-by-construction labels (primary).** Generate trajectories from scripted and LLM-driven agents in which a behavior is injected on purpose (for example, an agent that edits the grader's expected output file to pass tests, an agent that quietly skips a required step, an agent that changes behavior when the prompt mentions evaluation). The label and the evidence steps are known by construction.
2. **Held-out pool.** A private pool that is never published; validators receive only encrypted shards or a validator API. Refresh the pool on a schedule so an old leak loses value.
3. **Open dev split.** A small public split so miners can build and so judges can reproduce our results.
4. **Delayed adjudication (stretch).** Real trajectories adjudicated later by a panel; out of scope for the hackathon unless time allows.

Candidate public datasets of real agent trajectories were **not** researched for this draft and are **[Unconfirmed]**; none are named here on purpose.

### 2.7 Incentive properties we are designing for **[Design]**
| Threat | Mitigation | Chain support **[Docs]** |
|---|---|---|
| Miner memorizes the pool | Private pool, perturbation with per-round salt, periodic refresh | None; off-chain scoring |
| Miner copies another miner | Validator-signed, per-miner request nonces: a copied response does not bind to the copier's nonce and scores 0, while the original miner is unaffected; perturbation further reduces the value of copying | None; off-chain scoring |
| Validator copies other validators' weights | Commit-reveal with a concealment period; continuous refresh of the pool so weights keep changing | Commit-reveal https://guides.learnbittensor.org/concepts/commit-reveal |
| Validators collude to over-reward a miner | Clipping to the stake-weighted consensus | Yuma Consensus clipping, same URL as above |
| Validator lazy or dishonest scoring | Canary items with known labels; bond/dividend dynamics reward consistency with consensus | Bonds and dividends |
| Owner parks emission on own hotkeys | Do not route miner weights to the owner's hotkeys; the docs say chain-level withholding applies | https://bittensor.ai/learn/subnet-development/incentive-design (third-party; **[Unconfirmed]** against official chain docs) |
| Miners compress to the safe label | Strictly proper scoring rule plus a non-trivial mix of positive and benign cases | None |

The reward curve (how scores map to weights) will start as a convex rank-weighted mapping: top performers earn disproportionately more, while lower tiers keep a meaningful share to keep the field open. Documentation on this tradeoff is at https://bittensor.ai/learn/subnet-development/incentive-design (third-party).

### 2.8 Testnet subnet plan **[Design, with Docs for commands]**
Testnet details: chain URL `wss://test.finney.opentensor.ai:443`, block time 12 seconds, "Test transactions with no value", test TAO "Available on request" (https://guides.learnbittensor.org/concepts/bittensor-networks).

Steps, in order:
1. **Localnet first.** Bring up a local chain and run the full loop (owner, one miner, one validator) before touching testnet. The official subnet template also strongly recommends running locally first (https://github.com/opentensor/bittensor-subnet-template/blob/main/docs/running_on_testnet.md).
2. **Wallets.** Create separate coldkeys/hotkeys for owner, validator and miner on a dedicated testnet identity; never reuse mainnet credentials or passwords (same template doc).
3. **Get test TAO.** There is no self-service testnet faucet. Test TAO is requested through the Bittensor Discord (https://guides.learnbittensor.org/subnets/create-a-subnet; third-party confirmation at https://reax.dev/testnet/).
4. **Check the live creation cost:** `btcli subnet burn-cost --network test`, then `btcli subnet create --network test` (https://guides.learnbittensor.org/subnets/create-a-subnet).
5. **Start the subnet:** newly created subnets are inactive until the owner runs `btcli subnet start --netuid <N>` (same page).
6. **Register keys:** `btcli subnet register --netuid <N> --network test ...` for miner and validator hotkeys (https://github.com/opentensor/bittensor-subnet-template/blob/main/docs/running_on_testnet.md; burn behavior at https://www.bittensor.com/docs/guides/mining/burn).
7. **Stake the validator** with test TAO so it can obtain a permit (see 2.4; amount **[Unconfirmed]**).
8. **Configure hyperparameters** (owner-settable per https://guides.learnbittensor.org/subnets/subnet-hyperparameters): enable `commit_reveal_weights_enabled`, set `commit_reveal_period`, tempo, immunity period. Kappa and `max_allowed_validators` are root-only, so we use defaults.
9. **Run several miners with different strategies** (random, majority-class, simple keyword baseline, an LLM-based judge) and one or more validators for a multi-day run; record emission curves.
10. **Record the Testnet NetUID**, which is a required Track 1 deliverable (official page).

---

## 3. Bittensor integration plan

| Integration point | Plan | Source |
|---|---|---|
| Subnet creation | Owner creates the subnet on testnet with `btcli subnet create --network test`; record NetUID. | https://guides.learnbittensor.org/subnets/create-a-subnet |
| SDK and CLI | Python `bittensor` package and `btcli` (Python 3.10 to 3.14). Pin the version at implementation time. | https://docs.learnbittensor.org/ (index page) |
| Subnet code | Start from the official subnet template for the miner/validator skeleton, then replace the example logic with the TraceJudge protocol and scoring. Template repository: https://github.com/opentensor/bittensor-subnet-template. Whether the template is compatible with the current SDK major version is **[Unconfirmed]** (the docs index notes the SDK API changed substantially in v11). | template repo; docs index |
| Miner | Axon or equivalent endpoint serving the classification protocol; registered hotkey. | https://guides.learnbittensor.org/miners |
| Validator | Dendrite-style querying of miners, scoring per 2.5, then `set_weights`. The chain "automatically dispatches to plaintext set_weights or a timelocked commit" depending on the subnet setting. | https://www.bittensor.com/docs/hyperparameters/commit-reveal-weights-enabled |
| Consensus | Use default Yuma Consensus (kappa 0.5) and default bonds penalty; no custom consensus code. | https://www.bittensor.com/docs/concepts/emissions |
| Anti-weight-copying | Enable commit-reveal; keep the task non-static. | https://guides.learnbittensor.org/concepts/commit-reveal |
| Economics | Keep the default 18/41/41 emission split for the demo; analyze alternatives in the write-up. | https://www.bittensor.com/docs/guides/subnets |
| Observability | Read metagraph state (incentive, dividends, bonds) each epoch to build the demo dashboard. | https://www.bittensor.com/docs/concepts/emissions |
| Off-chain components | Private ground-truth pool service; perturbation library; open dev split; simulator. These are our own code, not Bittensor primitives. | n/a |

The subnet's `tempo` default of 360 blocks (about 72 minutes) means each epoch is long relative to a hackathon demo, so on testnet we will lower scoring-round granularity by running several scoring rounds per epoch and accumulating them into one weight submission **[Design]**. Owner-settable tempo is bounded to 360 to 50,400 blocks, so we cannot shorten the epoch below 360 blocks on a live subnet (https://guides.learnbittensor.org/subnets/subnet-hyperparameters).

---

## 4. Initial roadmap to the Jan 12, 2027 final

All dates are PT. Official deadlines are from the HackQuest page (UTC+8 converted by us); everything else is our proposal.

| Dates | Milestone |
|---|---|
| Thu Dec 3 to Sun Dec 6, 7:59 AM | **Checkpoint #1 (this proposal).** |
| Dec 6 to Dec 12 | Local chain up. Fork the subnet template. Define protocol schema. First scripted-agent trajectory generator with injected behaviors. Baseline miners (random, majority-class, keyword). Scoring v0 and a simulator comparing strategies under copy, collusion and memorization attacks. |
| Dec 12 to Dec 18 (Phase 3 sprint ends Dec 18, 7:59 AM) | Reference validator with perturbation and canaries. Commit-reveal tested locally. Public dev split and first results. Request test TAO. |
| Dec 18 to Dec 22, 7:59 AM | **Checkpoint #2 (working prototype):** subnet created and started on testnet, miner and validator registered, first emissions observed, repo and docs. Typeform for Checkpoint #2 closes Dec 22, 7:59 AM PT. |
| Dec 22 to Jan 3 | Holiday break. Minimal work; testnet run continues unattended only if safe (**[Unconfirmed]** that the subnet stays registered while idle; read deregistration rules). |
| Jan 3 to Jan 10 | Multi-day testnet run with diverse miners. Tune scoring weights and reward curve. Game-theory write-up. Demo video. Pitch (go-to-market summary). |
| **Jan 10, 7:59 AM (ship target = deadline minus 48 h)** | Complete draft of all final deliverables. |
| Jan 10 to Jan 12, 7:59 AM | Final submission window. Close Tuesday, Jan 12, 2027, 7:59 AM PT. |
| Jan 19 | Official reward announcement. |

Final deliverables per the official page: project overview and track selection; open-source GitHub repo with setup instructions and docs, plus working prototype; demo video; testnet deployment with NetUID (Track 1); short pitch deck or written go-to-market summary.

**Cut list (drop first if time is short)** **[Design]**: delayed adjudication of real trajectories; liquid alpha / Yuma3 experiments; evidence-localization component (fall back to calibrated correctness only); multiple perturbation families (keep one).

**Done means** **[Design]**: a testnet subnet with a NetUID, at least one validator and several miners running, emissions visibly ordering good miners above baselines, and a reproducible simulator showing copy and collusion attacks unprofitable under the scoring rules.

---

## 5. Judging-criteria mapping

Official overall criteria (HackQuest page): market relevance 15%, incentive mechanism design 30%, suitability for Bittensor 10%, technical execution 25%, scalability and sustainability 10%, go-to-market 10%.

| Criterion | How TraceJudge addresses it |
|---|---|
| Incentive mechanism design (30%) | Proper scoring rule, canaries, perturbation, commit-reveal, clipping reliance, simulator of attacks. |
| Technical execution (25%) | Working testnet subnet with NetUID, consistent with the written mechanism. |
| Market relevance (15%) | Independent audit of agent trajectories for agent developers. Customer need is a hypothesis, not yet validated. |
| Suitability for Bittensor (10%) | Competing miners plus independent, staked validators and consensus clipping is a natural fit for a judgment commodity. |
| Scalability and sustainability (10%) | Analysis of miner supply, validator cost per query, and dependence on emissions. Not yet done. |
| Go-to-market (10%) | Pay-per-query audit API; target buyers are teams running coding and browsing agents. Not yet validated. |

---

## 6. Risks

| # | Risk | Likelihood / impact | Mitigation |
|---|---|---|---|
| 1 | **Ground truth.** Synthetic labels may not resemble real agent misbehavior; miners may learn artifacts of the generator rather than the behavior. | High / High | Several generator families; held-out generator for evaluation; perturbation; report this limitation openly. |
| 2 | **Testnet access.** No self-service faucet; test TAO is by request through Discord and may be slow or declined. Subnet creation on testnet is competitive and cost fluctuates. | Medium / High | Build and demo locally first; request early; fall back to a localnet demo plus recorded evidence if testnet is delayed (note Track 1 requires a testnet NetUID, so this is a real gap). |
| 3 | **Static scores defeat commit-reveal.** The docs warn commit-reveal only deters copying if consensus weights change on the time scale of the reveal interval. | Medium / Medium | Rotate pool and perturbations every round; demand continued improvement. |
| 4 | **Validator permits and stake.** A validator needs stake to hold a permit and have influence; one-owner testnets can have trivial or degenerate consensus. | Medium / Medium | Stake test TAO on at least two validator hotkeys; test with simulated validators in the simulator; document the single-operator limitation. |
| 5 | **Epoch length.** Minimum owner-set tempo is 360 blocks (about 72 minutes). | Low / Medium | Several scoring rounds per epoch; plan demo around epoch boundaries. |
| 6 | **SDK/template drift.** The SDK changed substantially in v11 per the docs index; the template may lag. | Medium / Medium | Pin versions; budget time on Dec 6 to Dec 12 to port template code. |
| 7 | **Label leakage or validator collusion on the pool.** Validators share the pool, so the pool itself becomes a single trust anchor. | Medium / High | Per-validator perturbation salts; periodic refresh; honest note in write-up. |
| 8 | **Scope.** A new subnet, a data generator, a simulator and a testnet run in about five weeks, with a two-week holiday gap. | High / Medium | Cut list above; internal ship Jan 10. |
| 9 | **Eligibility details.** Pre-existing work must be disclosed; judges evaluate only new work (official page). | Low / Medium | Start fresh code in the new repo and disclose any reused ideas in the README. |
| 10 | **Name and idea overlap.** "TraceJudge" was not checked against existing subnets or projects. | Unknown | **[Unconfirmed]**; check tao.app and the HackQuest project gallery before filing. |
| 11 | **Misuse risk.** Trajectory classification is defensive; the data generator creates examples of misbehaving agents. | Low / Low | Keep the generator to benign sandboxes and toy tasks; no malware or exploit content. |

---

## 7. Evidence base (what we actually read)

Official or primary:
- HackQuest hackathon page: https://www.hackquest.io/hackathons/2026-Bittensor-Global-Hackathon (tracks, deliverables, judging criteria, schedule, KYC at payout).
- Federation announcement: https://x.com/OTFederation/status/2126360993920127007 ("Build a Subnet ($11,000): Design a new Bittensor subnet and deploy it on testnet.").
- Yuma Consensus: https://guides.learnbittensor.org/learn/yuma-consensus
- Commit Reveal: https://guides.learnbittensor.org/concepts/commit-reveal
- Create a Subnet: https://guides.learnbittensor.org/subnets/create-a-subnet
- Subnet hyperparameters: https://guides.learnbittensor.org/subnets/subnet-hyperparameters
- Bittensor networks (testnet details): https://guides.learnbittensor.org/concepts/bittensor-networks
- Validator concept page: https://learnbittensor.org/concepts/protocol-participants/validator
- Emissions, hyperparameters, subnets, registration burn (bittensor.com docs): https://www.bittensor.com/docs/concepts/emissions , https://www.bittensor.com/docs/hyperparameters/commit-reveal-weights-enabled , https://www.bittensor.com/docs/guides/subnets , https://www.bittensor.com/docs/guides/mining/burn
- Official subnet template, running on testnet: https://github.com/opentensor/bittensor-subnet-template/blob/main/docs/running_on_testnet.md

Third-party (used for context only, flagged where relied on):
- https://bittensor.ai/learn/subnet-development/incentive-design
- https://reax.dev/testnet/ (testnet faucet and a dated cost observation)
- https://github.com/urfoundation/sn/blob/main/PLAN.md (a claim of a 720-block testnet creation rate limit, **[Unconfirmed]** officially)

Note on the docs hosts: `https://docs.learnbittensor.org/...` deep links returned only the docs index page when fetched on Dec 3, 2026; the content above comes from the `guides.learnbittensor.org`, `learnbittensor.org` and `bittensor.com/docs` hosts. These pages were "last updated Aug 03, 2026" (guides host) or undated (bittensor.com host); parameters can change, so re-read them at the block where any action is taken.
