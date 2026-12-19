# ADR-0001: Architecture baseline — hexagonal modular monolith over a pluggable chain port

## Status
Accepted — 2026-12-11 (retroactive baseline for the CP2 build; applies the 10-pillar Software Architecture standard).

## Context
TraceJudge is a Bittensor-subnet design for verifying agent trajectories, delivered for the 2026 Bittensor Global Hackathon. The track ultimately needs a live **testnet** NetUID, which requires wallets, registration and TAO — actions that only the owner may authorise. Until then every claim must be reproducible offline, with no keys, no paid APIs and no network chain. bittensor v11 removed Axon/Dendrite/Synapse, so miner↔validator transport is our own HTTP layer. Dominant quality attributes: **safety (no unauthorised chain action)**, **reproducibility**, **scoring correctness**, **honesty of claims**, **modifiability** (swap simulation for testnet later).

## Decision
1. **Modular monolith** in one Python repo: `backend/tracejudge` (domain) + `backend/api` (FastAPI demo API) + `backend/neurons` (miner service, HTTP transport, local net runner) + `web/` (Vite/React dashboard) + `api/index.py` (Vercel shim).
2. **Hexagonal boundaries.** The domain package never imports `api`, `neurons`, web/network frameworks (FastAPI, httpx, requests, uvicorn, sockets) or the bittensor SDK at module top level. Intra-domain layer ranks: kernels (`features`, `yuma`, `trajectories`, `protocol`, `chain`) < `perturb` < `scoring`/`miners` < `validator` < `subnet` < `experiments`.
3. **One chain port.** `ChainBackend` (Protocol) with `LocalChain` (default, in-memory, pure-Python Yuma + commit-reveal) and `TestnetChain` (a seam guarded by `TRACEJUDGE_TESTNET_AUTHORIZED=mark-approved` and `network == "test"`, no registration/stake/transfer/faucet code).
4. **Versioned wire protocol.** `POST /tracejudge/v1/judge` with `PROTOCOL_VERSION = 1` in the body; responses are validated by pydantic (anti-corruption layer) before scoring; invalid responses score zero.
5. **Data ownership.** Experiments own `results/*.json`; `export_web_data.py` publishes to `web/public/data`. No database, no secrets, no user data.
6. **Everything simulated is labelled.** README, API (`"kind": "SIMULATED"`), dashboard and WRITEUP state it.
7. **Enforcement:** `scripts/architecture-fitness.py` in CI plus the existing pytest/vitest suites and gitleaks.

## Alternatives considered
| Option | Why not |
|---|---|
| Build directly on a Bittensor testnet | Needs wallets/TAO/registration the owner must authorise; non-reproducible; judges cannot re-run it |
| Fork Subtensor / use its Yuma code | Licence and drift risk; we re-implemented from the public description and test it as pure functions |
| Microservices (validator, miner, scorer, chain as services) | No scaling or team boundary; adds deployment cost; HTTP is already used where it matters (miner protocol) |
| Next.js full-stack | Python is the language of the scoring/experiments; a static dashboard + one Python function is simpler |
| Real LLM miners | Paid APIs, non-determinism and key handling; out of scope for a design-validation build |

## Consequences
**Positive:** deterministic, auditable experiments; a one-line swap to testnet behind `ChainBackend`; the dangerous capability is physically absent from the code; adapters can be replaced without touching the domain.
**Negative / accepted:** simulated results don't prove on-chain behaviour; synthetic generator risk (28.5 % accuracy on the held-out family); our Yuma may drift from Subtensor; demo API uses permissive CORS (no secrets, GET/POST only).
**Follow-ups:** (a) on the owner's go for testnet, add an ADR for key custody and a live-chain integration test behind the guard; (b) if a second miner transport appears, extend `protocol.py` with `PROTOCOL_VERSION = 2` rather than mutating v1; (c) revisit CORS before any authenticated endpoint.
