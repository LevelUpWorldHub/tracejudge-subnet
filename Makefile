# TraceJudge v1 - one-command reproduction. All numbers in results/ and web/public/data come from these targets. SIMULATED only.
PY ?= .venv/bin/python

.PHONY: setup experiments quick web-data reproduce test api web localnet miner

setup:
	python3 -m venv .venv
	.venv/bin/pip install -q -r backend/requirements.txt
	cd web && npm ci

experiments: ; $(PY) backend/scripts/run_experiments.py           # ~7 min on 8 vCPU -> results/*.json
quick:       ; $(PY) backend/scripts/run_experiments.py --quick   # ~3 min -> runs/quick (not committed)
web-data:    ; $(PY) backend/scripts/export_web_data.py           # results -> web/public/data + summary.json

reproduce: experiments web-data

test:
	cd backend && ../$(PY) -m pytest -q
	cd web && npm test

api:
	cd backend && ../$(PY) -m uvicorn api.app:app --host 127.0.0.1 --port 8000

localnet:    ; cd backend && ../$(PY) -m neurons.run_localnet --epochs 8 --commit-reveal 1
miner:       ; cd backend && ../$(PY) -m neurons.miner_server --port 8091

web:
	cd web && npm ci && npm run build
