# Fitness functions — TraceJudge

Executable architecture rules. `scripts/architecture-fitness.py` (Python stdlib only; also run by `.github/workflows/architecture.yml`) complements the existing `CI` workflow (gitleaks, backend pytest, web lint/vitest/build).

| # | Fitness function | Pillar | Where |
|---|---|---|---|
| 1 | Architecture docs exist: README (10 pillars + 2 Mermaid C4 diagrams), ADR-0001 sections, this file | 02, 10 | `architecture-fitness.py` |
| 2 | Domain layering: every `backend/tracejudge` module has a rank and imports only strictly lower ranks; no import cycles | 03, 04 | `architecture-fitness.py` |
| 3 | Domain never imports `api` / `neurons`, and has no FastAPI/httpx/requests/uvicorn/socket imports | 03, 04 | `architecture-fitness.py` |
| 4 | bittensor SDK never imported at module top level anywhere in `backend/` (lazy, testnet-only) | 09 | `architecture-fitness.py` |
| 5 | `api` and `neurons` adapters do not import each other | 04 | `architecture-fitness.py` |
| 6 | Testnet seam keeps both guards (`TRACEJUDGE_TESTNET_AUTHORIZED`, `mark-approved`, `network != "test"`) and has no stake/transfer/faucet/subnet-creation calls | 09 | `architecture-fitness.py` + `backend/tests/test_api_seam.py` |
| 7 | Wire protocol stays versioned (`PROTOCOL_VERSION`, `/tracejudge/v1/judge`) | 08 | `architecture-fitness.py` |
| 8 | README keeps the `SIMULATED` disclaimer | 01 | `architecture-fitness.py` |
| 9 | `web/` never imports `backend`; browser `fetch` only in `data.ts` and `Playground.tsx` | 04, 09 | `architecture-fitness.py` |
| 10 | Complexity budgets: backend files ≤ 600 lines, web files ≤ 400, Vercel shim `api/index.py` ≤ 30 lines | 03 | `architecture-fitness.py` |
| 11 | Scoring / Yuma / protocol / subnet / trajectories / API behaviour: pytest suite (`backend/tests`, 39 tests) | 09 | existing `CI` (backend job) |
| 12 | Dashboard logic: Vitest (`lib.test.ts`, `summary.test.ts`), `tsc --noEmit`, production build | 09 | existing `CI` (web job) |
| 13 | Secrets: gitleaks scan on every push/PR | 09 | existing `CI` |
| 14 | Result honesty guards on committed `results/*.json` | 01 | `backend/tests/test_results.py` |
| 15 | 14-point pre-launch security gate | 09 | `pre-launch-security-gate` skill; hardening tracked separately |

**Adding a rule:** extend `RANKS` or `main()` in `scripts/architecture-fitness.py`, name the pillar, and record exceptions in an ADR.
