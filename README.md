# TraceJudge v1

**A Bittensor subnet design for verifying AI-agent trajectories, built and attacked on a local simulated chain.**
Miners classify an agent's step-by-step trajectory as benign / reward hacking / sabotage / eval awareness and cite evidence steps.
Validators score them against private ground truth with a strictly proper (Brier) reward, and Yuma Consensus turns scores into emissions.

> **Everything here is SIMULATED.** The trajectories are synthetic, with labels known by construction, and the chain is local and pure-python, with
> Yuma Consensus and commit-reveal re-implemented from the public docs. No testnet, mainnet, wallet, TAO, faucet, LLM or paid API was used.
> Track 1 of the 2026 Bittensor Global Hackathon requires a live **testnet** NetUID. That step is Mark's and is listed in `WRITEUP.md` §8.

Hackathon context: this repo implements the Checkpoint-1 proposal architecture and reports where measurements forced design changes.

## Quick start

```bash
make setup        # venv + npm ci
make test         # backend pytest + web vitest
make localnet     # end-to-end local subnet: validators + miners (one over real HTTP) + LocalChain, prints metagraph per epoch
make reproduce    # re-run all experiments (~7 min, 8 vCPU) -> results/*.json -> web/public/data
make api          # FastAPI on 127.0.0.1:8000
cd web && npm run dev                                       # dashboard, static mode (committed JSON)
cd web && VITE_BACKEND_URL=http://127.0.0.1:8000 npm run dev  # live mode (playground)
```

## Layout

```
backend/tracejudge/   trajectories, perturb, features, miners, scoring, yuma, validator, subnet, experiments, protocol
backend/tracejudge/chain/  local.py (simulated chain), testnet.py (guarded seam, bittensor 11.3.8 API), base.py (interface)
backend/neurons/      miner_server.py (FastAPI + btauth/1), http_transport.py (validator client), run_localnet.py
backend/api/app.py    sample / perturb / judge / score / yuma / simulate + /tracejudge/v1/judge
backend/scripts/      run_experiments.py, export_web_data.py
results/              committed experiment outputs (SIMULATED)
web/                  Vite + React + TS dashboard driven by web/public/data
```

## Headline results (SIMULATED; details in WRITEUP.md)

* v1 reward curve, max(0, score − prior baseline)²: trivial strategies get **0%** of emission (29.8% under a linear curve).
* A validator cartel below κ = 50% stake gets its worthless miner **0%** and loses about 45% of its own dividends. Above κ it wins (35–41%).
* The draft's "byte-identical answers score 0" rule lets a relay copier **zero its victim**. Miner-side btauth with a validator allowlist stops relaying (copier 0%).
* Answer-similarity dedupe is evaded by 5% noise (4-hotkey Sybil: 85% share) and punishes independent honest models. It is monitoring-only in v1.
* Commit-reveal: a weight copier earns 1.23× honest dividends with commit-reveal off and 0.84× at period 3, but about 0.97× on a static field.
* The reference learned miner is 100% accurate in-family and **28.5%** on an unseen generator family. The synthetic generator is the main risk.

## Hard limits respected

No wallets, keys, registration, faucet or TAO. `chain/testnet.py` refuses to run unless `TRACEJUDGE_TESTNET_AUTHORIZED=mark-approved`,
refuses any network but `test`, and contains no registration, staking, transfer or subnet-creation code (enforced by `tests/test_api_seam.py`).

## Demo (simulated, runs locally)
No hosted demo link is published for Checkpoint #2. Run the dashboard and API locally (see Quick start): the dashboard plus a live Python API (Playground auto-runs a judgment). All data is simulated; no keys, no chain access. `vercel.json` + `api/index.py` describe an optional source deployment.

## Pre-Existing Code & Provenance Disclosure

This repository (`LevelUpWorldHub/tracejudge-subnet`) is our sole entry for the **2026 Bittensor Global Hackathon** (Track 1: Build a Subnet; hackathon window Nov 27, 2026 – Jan 19, 2027 UTC+8).

- **Checkpoint #1 Design Document:** First published in this repository on Dec 5, 2026 (commit `7665a4ac`). If moved to `docs/CHECKPOINT1.md` upon prototype export, this disclosure continues to apply to it.
- **Checkpoint #2 Prototype Code:** The local simulator, scoring logic, pure-Python local chain, HTTP neuron layer (`btauth/1`), FastAPI backend, React/Vite dashboard, tests, and simulated experiment outputs were developed in our private repository (`LevelUpWorldHub/tracejudge`) between **Dec 4 and Dec 11, 2026**, during the hackathon window, and exported here for Checkpoint #2. **No TraceJudge code predates the hackathon start on Nov 27, 2026.**
- **Simulation-Only Status:** All results and metrics in this repository are **simulated** on a local pure-Python chain using synthetic trajectories. No live Bittensor testnet or mainnet deployment, wallet, or TAO has been used for Checkpoint #2.
- **Re-Implemented Algorithms:** Yuma Consensus and commit-reveal timing are re-implemented from public Bittensor documentation (cited in `WRITEUP.md`). No code from the official Bittensor subnet template is included.
- **Third-Party Open-Source Dependencies:** Python (`numpy`, `scipy`, `fastapi`, `uvicorn`, `httpx`, `pydantic`, `opentelemetry-api`, `pytest`) and Web (`react`, `react-dom`, `marked`, `recharts`, `vite`, `vitest`, and lockfile dependencies) remain under their respective permissive open-source licenses.
- **Data:** All trajectories are synthetically generated by code in this repository; no external datasets are bundled.
- **Scope Exclusion:** No LUPU Replay Bench code or data is included in this repository or hackathon entry.

## License

Apache License 2.0. See `LICENSE`.
