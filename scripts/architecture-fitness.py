#!/usr/bin/env python3
"""Architecture fitness functions (executable architecture rules). Python 3 standard library only.

Run from anywhere:  python3 scripts/architecture-fitness.py   (exit 0 = all rules hold, 1 = violation)
Documented in docs/architecture/fitness-functions.md. Rules are rank/pattern based, not exact snapshots,
so adding a module or an import in the right layer never breaks the check; crossing a boundary does.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FAILS: list[str] = []
PASSES: list[str] = []


def rule(name: str, ok: bool, detail: str = "") -> None:
    (PASSES if ok else FAILS).append(name if ok else f"{name}: {detail}")
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else f"  -> {detail}"))


def read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8", errors="replace")


def files(glob: str) -> list[Path]:
    return sorted(p for p in ROOT.glob(glob) if p.is_file())


def strip_comments(src: str, line_prefix: str) -> str:
    """Drop whole-line comments so prose that mentions a forbidden API does not trip a rule."""
    return "\n".join(l for l in src.splitlines() if not l.lstrip().startswith(line_prefix))


# ---------------------------------------------------------------- documentation (Pillars 02 + 10)
def check_docs() -> None:
    readme, adr, ff = "docs/architecture/README.md", "docs/architecture/adr/0001-architecture-baseline.md", "docs/architecture/fitness-functions.md"
    for rel in (readme, adr, ff):
        rule(f"doc exists: {rel}", (ROOT / rel).is_file(), "missing")
    if (ROOT / readme).is_file():
        t = read(readme)
        missing = [n for n in range(1, 11) if not re.search(rf"^##.*\bPillar {n:02d}\b", t, re.M)]
        rule("architecture README covers all 10 pillars", not missing, f"missing Pillar headings {missing}")
        blocks = re.findall(r"```mermaid\n(.*?)```", t, re.S)
        rule("README has >= 2 Mermaid diagrams (C4 L1 + L2)", len(blocks) >= 2, f"found {len(blocks)}")
        rule("README labels C4 Level 1 and Level 2", "C4 Level 1" in t and "C4 Level 2" in t, "labels absent")
    if (ROOT / adr).is_file():
        t = read(adr)
        miss = [h for h in ("Status", "Context", "Decision", "Alternatives considered", "Consequences") if not re.search(rf"^##\s+{h}\b", t, re.M)]
        rule("ADR-0001 has Status/Context/Decision/Alternatives/Consequences", not miss, f"missing {miss}")


# ---------------------------------------------------------------- import graphs
def ts_edges(base: str) -> dict[str, set[str]]:
    """module stem -> set of relative-import stems inside `base` (TypeScript)."""
    g: dict[str, set[str]] = {}
    for p in files(f"{base}/*.ts"):
        t = p.read_text(encoding="utf-8")
        g[p.stem] = {Path(m).stem for m in re.findall(r"""from\s+['"](\.{1,2}/[^'"]+)['"]""", t)}
    return g


def rust_edges(src: str) -> dict[str, set[str]]:
    """module -> set of sibling modules it uses via `crate::x` (Rust)."""
    g: dict[str, set[str]] = {}
    for p in files(f"{src}/*.rs"):
        if p.stem in ("lib", "main"):
            continue
        t = strip_comments(p.read_text(encoding="utf-8"), "//")
        deps = set(re.findall(r"\bcrate::(\w+)", t))
        for grp in re.findall(r"\bcrate::\{([^}]*)\}", t):
            deps |= {x.strip().split("::")[0] for x in grp.split(",") if x.strip()}
        g[p.stem] = deps - {p.stem}
    return g


def py_edges(pkg_dir: str, pkg: str) -> dict[str, set[str]]:
    """module -> set of sibling modules (relative `from . import x` / `from .x import y` / absolute pkg.x)."""
    import ast

    g: dict[str, set[str]] = {}
    for p in files(f"{pkg_dir}/*.py"):
        if p.stem == "__init__":
            continue
        deps: set[str] = set()
        for n in ast.walk(ast.parse(p.read_text(encoding="utf-8"))):
            if isinstance(n, ast.ImportFrom) and n.level == 1:
                if n.module:
                    deps.add(n.module.split(".")[0])
                else:
                    deps |= {a.name for a in n.names}
            elif isinstance(n, ast.ImportFrom) and n.level == 0 and n.module and n.module.split(".")[0] == pkg:
                parts = n.module.split(".")
                if len(parts) > 1:
                    deps.add(parts[1])
                else:
                    deps |= {a.name for a in n.names}
        g[p.stem] = deps - {p.stem, "__init__"}
    return g


def check_layers(label: str, graph: dict[str, set[str]], ranks: dict[str, int]) -> None:
    """A module may depend only on modules of strictly lower rank (=> dependency direction + acyclic)."""
    unranked = sorted(set(graph) - set(ranks))
    rule(f"{label}: every module has a layer rank", not unranked, f"unranked modules {unranked}: add them to RANKS")
    bad = [f"{a}(L{ranks[a]}) -> {b}(L{ranks[b]})" for a, ds in graph.items() if a in ranks for b in ds if b in ranks and ranks[b] >= ranks[a]]
    rule(f"{label}: dependencies point to strictly lower layers", not bad, "; ".join(bad))


def check_acyclic(label: str, graph: dict[str, set[str]]) -> None:
    state: dict[str, int] = {}
    cyc: list[str] = []

    def dfs(n: str, path: list[str]) -> None:
        state[n] = 1
        for m in graph.get(n, ()):
            if state.get(m) == 1:
                cyc.append(" -> ".join(path + [n, m]))
            elif m in graph and state.get(m) is None:
                dfs(m, path + [n])
        state[n] = 2

    for n in graph:
        if state.get(n) is None:
            dfs(n, [])
    rule(f"{label}: no import cycles", not cyc, "; ".join(cyc[:3]))


def forbid(label: str, glob: str, pattern: str, comment_prefix: str | None = None, allow: tuple[str, ...] = ()) -> None:
    """No file matching `glob` (except names in `allow`) may match regex `pattern`."""
    rx, hits = re.compile(pattern), []
    for p in files(glob):
        if p.name in allow:
            continue
        t = p.read_text(encoding="utf-8", errors="replace")
        if comment_prefix:
            t = strip_comments(t, comment_prefix)
        for m in rx.finditer(t):
            hits.append(f"{p.relative_to(ROOT)}:{t[:m.start()].count(chr(10)) + 1} `{m.group(0)[:40]}`")
    rule(label, not hits, "; ".join(hits[:6]))


def confined(label: str, glob: str, pattern: str, only_in: tuple[str, ...], comment_prefix: str | None = None) -> None:
    """`pattern` may appear only in the files named in `only_in` (capability confinement)."""
    forbid(label, glob, pattern, comment_prefix, allow=only_in)


def file_budget(label: str, glob: str, max_lines: int) -> None:
    big = [f"{p.relative_to(ROOT)}={len(p.read_text(errors='replace').splitlines())}" for p in files(glob) if len(p.read_text(errors="replace").splitlines()) > max_lines]
    rule(f"{label}: no source file over {max_lines} lines (complexity budget)", not big, "; ".join(big))


def size_budget(label: str, rel: str, max_bytes: int) -> None:
    p = ROOT / rel
    rule(f"{label}: {rel} <= {max_bytes} bytes", p.is_file() and p.stat().st_size <= max_bytes, f"{p.stat().st_size if p.is_file() else 'missing'} bytes")


def cargo_deps(label: str, manifest: str, allowed: set[str]) -> None:
    t = read(manifest)
    sec = re.search(r"^\[dependencies\](.*?)(?=^\[|\Z)", t, re.S | re.M)
    names = set(re.findall(r"^([A-Za-z0-9_\-]+)\s*=", sec.group(1), re.M)) if sec else set()
    extra = sorted(names - allowed)
    rule(f"{label}: runtime dependencies stay within the allow-list", not extra, f"unapproved runtime deps {extra} (add an ADR, then extend the allow-list)")


def must_contain(label: str, rel: str, *needles: str) -> None:
    t = read(rel) if (ROOT / rel).is_file() else ""
    miss = [n for n in needles if n not in t]
    rule(label, not miss, f"{rel} lacks {miss}")


# ================================================================ TraceJudge rules
# Style: hexagonal modular monolith. backend/tracejudge = pure domain + ports; backend/api and backend/neurons = adapters; web/ = dashboard.
RANKS = {"features": 0, "yuma": 0, "trajectories": 0, "protocol": 0, "chain": 0,
         "perturb": 1, "scoring": 2, "miners": 2, "validator": 3, "subnet": 4, "experiments": 5}
NET = r"(?m)^\s*(import|from)\s+(fastapi|httpx|requests|uvicorn|starlette|urllib|socket|aiohttp|websockets)\b"


def main() -> int:
    check_docs()
    g = py_edges("backend/tracejudge", "tracejudge")
    check_layers("domain layers (pure kernels < perturb < scoring/miners < validator < subnet < experiments)", g, RANKS)
    check_acyclic("domain", g)
    forbid("domain never imports its adapters (api, neurons)", "backend/tracejudge/**/*.py", r"(?m)^\s*(import|from)\s+(api|neurons)\b")
    forbid("domain has no web/network framework imports", "backend/tracejudge/**/*.py", NET)
    forbid("bittensor SDK is imported lazily and only in chain/testnet.py, neurons/ (never at module top level)", "backend/**/*.py", r"(?m)^(import bittensor|from bittensor)")
    forbid("api adapter and neurons adapter do not import each other", "backend/api/*.py", r"(?m)^\s*(import|from)\s+neurons\b")
    forbid("neurons adapter does not import the api adapter", "backend/neurons/*.py", r"(?m)^\s*(import|from)\s+api\b")
    # testnet seam: guarded and incapable of money-moving / registration calls
    must_contain("testnet seam is double-guarded (env approval + network == test)", "backend/tracejudge/chain/testnet.py", "TRACEJUDGE_TESTNET_AUTHORIZED", "mark-approved", 'network != "test"')
    forbid("testnet seam has no stake/transfer/faucet/subnet-creation calls", "backend/tracejudge/chain/testnet.py", r"\.(add_stake|unstake|transfer|burned_register|register_network|faucet|create_subnet)\(", "#")
    must_contain("wire protocol is explicitly versioned", "backend/tracejudge/protocol.py", "PROTOCOL_VERSION", "/tracejudge/v1/judge")
    must_contain("README keeps the SIMULATED disclaimer", "README.md", "SIMULATED")
    forbid("web/ never imports backend code", "web/src/**/*.ts*", r"from\s+['\"][./]*backend")
    confined("browser network calls are confined to data.ts (static JSON) and Playground.tsx (API)", "web/src/**/*.ts*", r"\bfetch\(", ("data.ts", "Playground.tsx", "lib.test.ts", "summary.test.ts"))
    file_budget("backend complexity", "backend/**/*.py", 600)
    file_budget("web complexity", "web/src/**/*.ts*", 400)
    file_budget("vercel shim stays thin", "api/index.py", 30)
    print(f"\n{len(PASSES)} passed, {len(FAILS)} failed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
