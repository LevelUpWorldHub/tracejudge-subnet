"""Vercel entrypoint: serves the TraceJudge FastAPI app (simulated, no keys, no chain access) under /api/* and /tracejudge/*.

The backend package is also called `api`, so load it by file path to avoid clashing with this /api function folder."""
import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
_spec = importlib.util.spec_from_file_location("tracejudge_api_app", ROOT / "backend" / "api" / "app.py")
_mod = importlib.util.module_from_spec(_spec)
sys.modules["tracejudge_api_app"] = _mod
_spec.loader.exec_module(_mod)
app = _mod.app  # ASGI app picked up by the Vercel Python runtime
