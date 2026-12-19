# TraceJudge — Architecture (10-pillar baseline)

> Style: **hexagonal modular monolith** — a pure, deterministic domain package (`backend/tracejudge`) with a `ChainBackend` port, and three adapters: HTTP API (`backend/api`), miner/validator network (`backend/neurons`), and the React dashboard (`web/`). Everything is **SIMULATED** (synthetic trajectories, local pure-Python chain).
> Decision record: [ADR-0001](adr/0001-architecture-baseline.md) · Executable rules: [fitness-functions.md](fitness-functions.md) · Security: 14-point [pre-launch security gate](#pillar-09--evolution--production).

## Pillar 01 — Foundations & role

**What it is.** A Bittensor-subnet *design* for verifying AI-agent trajectories: miners classify a trajectory (benign / reward hacking / sabotage / eval awareness) and cite evidence steps; validators score them against private ground truth with a strictly proper (Brier-based) reward; Yuma Consensus turns validator weights into emissions. Built and attacked on a local simulated chain for the 2026 Bittensor Global Hackathon (CP2).

| Stakeholder | Wants | Drives |
|---|---|---|
| Hackathon judges | Reproducible numbers, honest limits, a live demo | Determinism, `make reproduce`, SIMULATED labelling |
| Subnet designers / validators | Incentive design that resists copying, Sybils, cartels | Scoring correctness, attack experiments |
| Miners | Rewards that favour honest calibrated answers | Strictly proper scoring |
| The owner (testnet gate) | No wallet, TAO or mainnet action without explicit approval | Guarded `TestnetChain` seam |

**Constraints.** No keys, wallets, faucet, TAO, paid API or LLM in any test/experiment; Yuma and commit-reveal are re-implemented from public docs (not Subtensor source); bittensor v11 removed Axon/Dendrite/Synapse, so the transport is plain JSON over HTTP.

**Top NFRs.**

| # | Quality attribute | Target | Enforced by |
|---|---|---|---|
| 1 | **Safety / authorisation** | Real-chain access impossible without `TRACEJUDGE_TESTNET_AUTHORIZED=mark-approved` and `network == "test"`; no stake/transfer/faucet code | Boundary rules + `backend/tests/test_api_seam.py` |
| 2 | **Reproducibility** | Same seed ⇒ same results; `results/*.json` regenerate via `make reproduce` (~7 min, 8 vCPU) | Seeded RNG; `test_results.py` guards the committed results |
| 3 | **Scoring correctness** | Brier-based correctness is strictly proper; component weights 0.60 / 0.20 / 0.10 / 0.10 | `test_scoring_yuma.py` |
| 4 | **Honesty of claims** | Every number labelled SIMULATED; README/WRITEUP disclaimers | Rule: README keeps `SIMULATED` |
| 5 | **Modifiability** | Domain independent of web frameworks and chain SDK; adapters swappable | Layering + import rules in CI |

**Functional vs non-functional.** Functional: generate trajectories → perturb (salted) → query miners → score → dedupe → EMA → set weights → Yuma epoch → emissions. Non-functional: the table above.

## Pillar 02 — Architectural thinking

| Trade-off | Chosen | Cost | Guard |
|---|---|---|---|
| Real testnet vs local sim | Local `LocalChain` by default | Not a live NetUID (a documented owner step) | `TestnetChain` seam, double-guarded |
| Use Subtensor/bittensor code vs re-implement Yuma | Re-implement from public docs (`yuma.py`) | Possible divergence from chain | `test_sdk_compat.py`, pure-function tests |
| Dedupe by answer similarity vs not | Monitoring-only in v1 | Sybils with 5 % noise evade it | Documented in WRITEUP, attack experiments |
| Heavy frameworks vs plain JSON/HTTP | Plain JSON + FastAPI + btauth/1 | Own protocol versioning | Versioned `/tracejudge/v1/judge` |
| Synthetic data vs real trajectories | Synthetic, labels by construction | Generalisation gap (28.5 % on held-out `ops` family) | Held-out family measured every run |

**Debt / evolutionary pressure.** The synthetic generator is the main risk (see WRITEUP). `experiments.py` (455 lines) is the largest module and is bounded by the 600-line complexity budget. `CORS allow_origins=["*"]` on the demo API is acceptable for a no-secret simulated service and must be revisited before any authenticated endpoint exists.
**Conway's law.** One team, one repo; the module boundaries mirror the Bittensor roles (miner / validator / chain) rather than org boundaries.

## Pillar 03 — Design principles · Pillar 04 — Styles & patterns

**Style: hexagonal modular monolith.** Dependencies point inward; the domain imports only `numpy`/`scipy`/`pydantic`.

| Layer (rank) | Modules in `backend/tracejudge` | May depend on |
|---|---|---|
| 0 — Pure kernels & ports | `features`, `yuma`, `trajectories`, `protocol`, `chain` (`ChainBackend` Protocol, `LocalChain`, guarded `TestnetChain`) | stdlib, numpy |
| 1 | `perturb` | trajectories |
| 2 | `scoring`, `miners` | perturb, trajectories, features |
| 3 | `validator` | scoring, perturb, trajectories |
| 4 | `subnet` | validator, chain |
| 5 | `experiments` | everything below |
| Adapters | `backend/api/app.py` (FastAPI), `backend/neurons/*` (miner server, HTTP transport, local net runner), `api/index.py` (Vercel shim), `web/` (Vite + React) | the domain package (never the reverse) |

- **Ports & adapters.** `ChainBackend` (`metagraph`, `set_weights`, `visible_weights`, `run_epoch`) is the only chain port; `LocalChain` and `TestnetChain` are interchangeable adapters. The miner wire protocol (`protocol.py`) is a transport-agnostic DTO layer.
- **Deep modules / simplicity.** Small pure functions (`yuma.epoch`, `scoring.score_item`), no framework in the domain, `api/index.py` ≤ 30 lines.
- **Complexity budget:** no backend file > 600 lines, no web file > 400.

## Pillar 05 — Domain modeling

Bounded contexts and the context map:

| Context | Core model | Owns |
|---|---|---|
| **Trajectory Generation** (`trajectories`, `perturb`) | `Trajectory` (steps, label, evidence), salted `perturb` variants | Synthetic data, ground truth |
| **Miner Strategy** (`miners`, `features`) | Honest / mis-calibrated / attacker miners | Response behaviour |
| **Validation & Scoring** (`validator`, `scoring`) | `Pool`, `ValidatorConfig`, score components (correctness, evidence, consistency, format+latency), reward curve | Round flow, dedupe, EMA |
| **Consensus & Chain** (`yuma`, `chain`, `subnet`) | Weights `W`, stake `S`, κ clipping, commit-reveal, emissions | Metagraph, incentive, dividends |
| **Wire Protocol** (`protocol`) | `JudgeRequest`, `JudgeResponse`, `Step` | Versioned contract (anti-corruption layer between validators and arbitrary miners) |

**Ubiquitous language:** *trajectory, step, label (benign / reward_hacking / sabotage / eval_awareness), evidence, miner, validator, round, epoch, hotkey, metagraph, stake, weights, κ (kappa), Yuma, commit-reveal, incentive, dividends, perturbation, salt, consistency, SIMULATED*. `protocol.py` is the **anti-corruption layer**: untrusted miner JSON is validated into `JudgeResponse` (labels exact, probabilities ≥ 0 and sum to 1) before scoring.

## Pillar 06 — Data & persistence · Pillar 07 — Distributed systems

- **Data ownership.** Each experiment writes `results/*.json` (committed); `export_web_data.py` copies them to `web/public/data` for the dashboard. The `LocalChain` state is in-memory per run. No database; no secrets; no user data.
- **Consistency model.** Local chain is a single-process, deterministic state machine (strong consistency by construction). Commit-reveal is modelled with explicit epochs (commit in epoch *t*, reveal after period *p*); `visible_weights()` exposes only revealed weights.
- **Failure modes & idempotency.** `POST /tracejudge/v1/judge` is a pure function of the request (no side effects) ⇒ safe to retry; miner replies that fail validation score zero rather than raising. Unknown result names/families return 404/422. `/api/simulate` caps epochs ≤ 30, `/api/yuma` caps V ≤ 64, M ≤ 256. Stale/replayed/forged requests are rejected by `btauth/1` (401/403) in authorised testnet mode.
- **Distributed-systems stance.** Real Bittensor consensus (CAP, quorum, Raft-like finality) is Subtensor's job; this repo models only what the subnet logic needs (stake-weighted median clipping at κ = 0.5). The *fallacies* that matter — trusting miners, trusting the network — are handled by validating every miner response and authenticating validators at the miner.

## Pillar 08 — Integration & APIs

| Contract | Style | Versioning |
|---|---|---|
| `POST /tracejudge/v1/judge` — `JudgeRequest{version, round_id, trajectory_id, steps[≤400]}` → `JudgeResponse{version, probs, evidence}` | Sync JSON over HTTP, `btauth/1` signed in testnet mode | `PROTOCOL_VERSION = 1` in body **and** `/v1/` in the path |
| `GET /api/health`, `GET /api/results/{name}`, `GET /api/trajectory/sample`, `POST /api/perturb`, `/api/judge`, `/api/score`, `/api/yuma`, `/api/simulate` | Demo/playground API (pydantic-validated, size-capped) | Additive changes only; breaking changes get a new prefix + ADR |
| Static dashboard data `web/public/data/*.json` | Build-time export from `results/` | Regenerated by `make web-data` |
| `ChainBackend` Protocol | In-process port | Changing it requires updating both `LocalChain` and `TestnetChain` (guarded by tests) |

Orchestration, not choreography: the `Subnet`/`Validator` own the round flow; miners are stateless responders.

## Pillar 09 — Evolution & production

- **Evolution / strangler.** `LocalChain` → `TestnetChain` is a drop-in swap behind `ChainBackend`; the testnet step is an explicit owner action listed in `WRITEUP.md` §8. New attack experiments are added in `experiments.py` and exported without touching the domain.
- **Observability.** `GET /api/health` (version, chain mode, result inventory); `make localnet` prints the metagraph each epoch; `results/localnet_trace.json` is a committed trace of a full run; every response and result is labelled `SIMULATED`.
- **SLIs / SLOs (demo scale).** Availability of dashboard + `/api/health` 99.5 %; p95 `/api/judge` ≤ 2 s; `/api/simulate` completes within the 60 s Vercel function limit (`maxDuration: 60`); reproducibility SLI (target, checked manually before submission): committed `results/*.json` equals a fresh `make reproduce` for the same seeds.
- **Resilience.** Input caps on every endpoint, pydantic validation, bounded epochs, stateless functions (bulkhead per request), httpx timeouts in `http_transport.py`.
- **Security, least privilege & secrets.** No secrets in the repo (gitleaks in CI); no wallet/hotkey material; testnet mode requires two explicit guards plus allowlisted validator hotkeys. The mandatory **14-point pre-launch security gate** (`pre-launch-security-gate`) applies: this service has no accounts, payments, coupons or file uploads (those points are N/A-by-design); the applicable ones — API input validation/injection, rate/abuse limits, XSS in the dashboard, `/.env` and `/.git` blocking, no keys in the browser — are covered by the separate gate hardening for this repo. This baseline requires the gate to stay green.

## Pillar 10 — Practice & communication

### C4 Level 1 — System context

```mermaid
flowchart LR
  judge(["Hackathon judge / reviewer<br/>[Person]"])
  owner(["Repo owner<br/>[Person]<br/>approves any testnet step"])
  sys["TraceJudge<br/>[Software system]<br/>Bittensor subnet design for verifying agent trajectories (SIMULATED)"]
  bt[("Bittensor testnet / Subtensor<br/>[External system]<br/>NOT used unless owner authorises")]
  docs[("Bittensor public docs<br/>[External]<br/>Yuma, commit-reveal specs")]
  vercel["Vercel<br/>[External platform]<br/>dashboard + Python function"]
  judge -- "explores dashboard, playground, WRITEUP" --> sys
  owner -- "sets TRACEJUDGE_TESTNET_AUTHORIZED" --> sys
  sys -. "guarded seam, disabled by default" .-> bt
  docs -. "re-implemented from, no code copied" .-> sys
  sys -- "hosted on" --> vercel
```

### C4 Level 2 — Containers

```mermaid
flowchart TB
  user(["Judge / developer [Person]"])
  subgraph sys["TraceJudge"]
    web["Dashboard<br/>[Container: Vite + React + TS]<br/>web/ — static JSON + live playground"]
    api["HTTP API<br/>[Container: FastAPI, Vercel Python function]<br/>backend/api/app.py via api/index.py"]
    miner["Miner service<br/>[Container: FastAPI]<br/>backend/neurons/miner_server.py (btauth/1)"]
    net["Local net runner<br/>[Container: Python CLI]<br/>run_localnet.py + http_transport.py"]
    dom["Domain package<br/>[Component library: Python]<br/>trajectories, perturb, miners, scoring, validator, subnet, yuma, protocol"]
    chain["Chain port + adapters<br/>[Component]<br/>ChainBackend, LocalChain, guarded TestnetChain"]
    results[("Experiment results<br/>[JSON files]<br/>results/*.json, web/public/data")]
    exp["Experiment scripts<br/>[Python CLI]<br/>run_experiments.py, export_web_data.py"]
  end
  bt[("Bittensor testnet [External, off by default]")]
  user --> web
  web -- "static GET data/*.json" --> results
  web -- "POST /api/* (same origin)" --> api
  api --> dom
  miner --> dom
  net --> dom
  net -- "HTTP /tracejudge/v1/judge" --> miner
  dom --> chain
  exp --> dom
  exp -- "writes" --> results
  chain -. "TestnetChain: 2 guards" .-> bt
```

**Documenting views & decisions:** this file, [ADR-0001](adr/0001-architecture-baseline.md), [fitness-functions.md](fitness-functions.md), plus the existing `WRITEUP.md` (results and design changes). **Design review checklist:** did the domain gain a framework/SDK import? did the wire protocol change without a version bump? did any code path gain stake/transfer/faucet capability? is every new number labelled SIMULATED?
**Classic cases mapped:** this is a *reputation/incentive* system (closest classic: payments/ledger with idempotent, replay-protected requests), not commerce or feed.
