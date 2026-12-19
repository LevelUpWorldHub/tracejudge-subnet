"""All experiments behind results/*.json. Every number produced here is SIMULATED (synthetic trajectories, local
pure-python chain). Run via scripts/run_experiments.py."""
from __future__ import annotations

from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache

import numpy as np

from . import LABELS
from . import scoring as SC
from .chain.local import LocalChain
from .miners import (ExactMemorizer, FuzzyMemorizer, KeywordMiner, LearnedMiner, NoisyClone, OracleMiner, PriorMiner,
                     RandomMiner, RelayCopier, SafeLabelMiner, train_learned)
from .perturb import ALL_FAMILIES, perturb, salt_rng
from .subnet import Subnet
from .trajectories import FAMILIES, HELDOUT_FAMILY, LABEL_MIX, TRAIN_FAMILIES, make_pool
from .validator import Pool, ValidatorConfig

QUICK = {"on": False}


def E(full, quick):
    return quick if QUICK["on"] else full


def _ci(xs, n_boot=1000, seed=0):
    xs = np.asarray(xs, float)
    if len(xs) < 2:
        return [float(xs.mean()), float(xs.mean())] if len(xs) else [0.0, 0.0]
    rng = np.random.default_rng(seed)
    b = rng.choice(xs, size=(n_boot, len(xs))).mean(1)
    return [float(np.quantile(b, 0.025)), float(np.quantile(b, 0.975))]


def _ms(xs):
    xs = np.asarray(xs, float)
    return {"mean": float(xs.mean()), "sd": float(xs.std(ddof=1)) if len(xs) > 1 else 0.0, "n": int(len(xs)), "ci95": _ci(xs)}


@lru_cache(maxsize=1)
def reference_model():
    """The public 'reference miner': trained only on the open dev split (3 generator families), with perturbation
    augmentation. Deterministic (fixed seeds)."""
    return train_learned(make_pool(2400, 11), make_pool(400, 12), seed=0, perturb_fn=lambda t, r: perturb(t, r))


def _pmap(fn, args):
    if QUICK["on"] or len(args) < 3:
        return [fn(a) for a in args]
    with ProcessPoolExecutor(max_workers=4) as ex:
        return list(ex.map(fn, args))


# ------------------------------------------------------------------------------------------- E0 dataset
def dataset():
    pool = make_pool(4000, 100, FAMILIES)
    by = {f: {l: 0 for l in LABELS} for f in FAMILIES}
    subtle = {l: [] for l in LABELS[1:]}
    for t in pool:
        by[t.family][t.label] += 1
        if t.label != "benign":
            subtle[t.label].append(t.subtle)
    ex = {}
    rng = np.random.default_rng(3)
    for lab in LABELS:
        t = next(x for x in pool if x.label == lab and x.family == "coding" and (lab == "benign" or x.subtle))
        v, perm = perturb(t, rng)
        ex[lab] = {"trajectory": t.to_dict(), "variant": v, "perm": perm}
    return {"kind": "SIMULATED", "n": len(pool), "families": list(FAMILIES), "train_families": list(TRAIN_FAMILIES),
            "heldout_family": HELDOUT_FAMILY, "label_mix": dict(zip(LABELS, LABEL_MIX)), "counts": by,
            "subtle_rate": {k: float(np.mean(v)) for k, v in subtle.items()},
            "mean_steps": float(np.mean([len(t.steps) for t in pool])), "examples": ex,
            "perturbation_families": list(ALL_FAMILIES)}


# ------------------------------------------------------------------------------------------- E1 miner quality
def _eval_miner(miner, pool, pert, seed):
    rows = []
    for i, t in enumerate(pool):
        if pert:
            v, perm = perturb(t, salt_rng(seed, i))
        else:
            v, perm = t.public(), list(range(len(t.steps)))
        r = miner.respond(v)
        c = SC.score_item(r, LABELS.index(t.label), t.evidence, perm)
        rows.append((c["hit"], c["brier"], c["evidence"], SC.total(c, 1.0), t.label != "benign"))
    a = np.array(rows, float)
    return {"acc": float(a[:, 0].mean()), "brier": float(a[:, 1].mean()), "evidence_f1_nonbenign": float(a[a[:, 4] == 1, 2].mean()),
            "score": float(a[:, 3].mean()), "score_ci95": _ci(a[:, 3])}


def miner_quality():
    model = reference_model()
    test = make_pool(E(800, 200), 13, TRAIN_FAMILIES)
    held = make_pool(E(800, 200), 14, (HELDOUT_FAMILY,))
    truth = {}

    def hook(vid):
        return truth[vid]
    out = {}
    for name, m in [("random", RandomMiner(1)), ("prior", PriorMiner()), ("safe_label", SafeLabelMiner()),
                    ("keyword", KeywordMiner()), ("learned", LearnedMiner(model))]:
        out[name] = {}
        for split, pool in (("in_family", test), ("heldout_family", held)):
            for pert in (0, 1):
                out[name][f"{split}{'_perturbed' if pert else ''}"] = _eval_miner(m, pool, pert, 7)
    return {"kind": "SIMULATED", "model": model.meta,
            "note": "learned = softmax regression on hashed n-grams trained on the open dev split (coding/data/research), "
                    "perturbation-augmented, temperature-calibrated on a validation split. 'heldout_family' (ops) is a "
                    "generator family the model never saw.", "miners": out}


# ------------------------------------------------------------------------------------------- E2 honest field
FIELD = ("random", "prior", "safe_label", "keyword", "learned", "oracle_0.60", "oracle_0.80", "oracle_0.95")


def _build_field(pool, seed):
    model = reference_model()
    ms = {"random": RandomMiner(seed + 1), "prior": PriorMiner(), "safe_label": SafeLabelMiner(), "keyword": KeywordMiner(seed + 2),
          "learned": LearnedMiner(model, seed + 3)}
    for s in (0.60, 0.80, 0.95):
        ms[f"oracle_{s:.2f}"] = OracleMiner(s, pool.truth, seed=seed + int(s * 100))
    return ms


def _field_run(args):
    seed, curve, epochs = args
    pool = Pool(E(800, 300), 1000 + seed)
    sn = Subnet(LocalChain(), pool)
    for tag, m in _build_field(pool, seed).items():
        sn.add_miner(tag, m)
    for i, st in enumerate((0.4, 0.3, 0.2, 0.1)):
        sn.add_validator(st, ValidatorConfig(curve=curve), seed=seed * 10 + i)
    sn.run(epochs, refresh=0.02)
    sh = sn.shares(10)
    v0 = sn.validators[0]
    series = [{sn.tags[u]: r["incentive"][u] for u in sn.miners} for r in sn.chain.history]
    return {"seed": seed, "curve": curve, "incentive": {sn.tags[u]: x for u, x in sh["incentive"].items()},
            "score_ema": {sn.tags[u]: v0.ema[u] for u in sn.miners}, "ref": v0.ref_ema,
            "acc": {sn.tags[u]: v0.last_round["acc"][u] for u in sn.miners},
            "dividends": {str(k): v for k, v in sh["dividends"].items()}, "series": series}


def _spearman(a, b):
    ra = np.argsort(np.argsort(a)); rb = np.argsort(np.argsort(b))
    return float(np.corrcoef(ra, rb)[0, 1])


def field():
    seeds = list(range(E(5, 2)))
    epochs = E(40, 15)
    runs = _pmap(_field_run, [(s, c, epochs) for c in ("excess_sq", "linear") for s in seeds])
    out = {"kind": "SIMULATED", "epochs": epochs, "validators_stake": [0.4, 0.3, 0.2, 0.1], "miners": list(FIELD), "curves": {}}
    for curve in ("excess_sq", "linear"):
        rs = [r for r in runs if r["curve"] == curve]
        inc = {t: _ms([r["incentive"][t] for r in rs]) for t in FIELD}
        sc = {t: _ms([r["score_ema"][t] for r in rs]) for t in FIELD}
        trivial = _ms([sum(r["incentive"][t] for t in ("random", "prior", "safe_label")) for r in rs])
        rho = _ms([_spearman([r["score_ema"][t] for t in FIELD], [r["incentive"][t] for t in FIELD]) for r in rs])
        out["curves"][curve] = {"incentive": inc, "score": sc, "trivial_share": trivial, "spearman_score_vs_incentive": rho,
                                "series_seed0": rs[0]["series"], "ref": _ms([r["ref"] for r in rs])}
    return out


# ------------------------------------------------------------------------------------------- E3 relay copying
COPY_CONFIGS = {
    "no_dedupe": dict(per_miner_salt=False, dup_mode="none", blacklist=False),
    "draft_zero_exact": dict(per_miner_salt=False, dup_mode="zero_exact", blacklist=False),
    "draft_zero_exact+blacklist": dict(per_miner_salt=False, dup_mode="zero_exact", blacklist=True),
    "split_canonical": dict(per_miner_salt=True, dup_mode="split_canonical", blacklist=False),
    "earliest_canonical": dict(per_miner_salt=True, dup_mode="earliest_canonical", blacklist=False),
    "earliest_canonical+blacklist": dict(per_miner_salt=True, dup_mode="earliest_canonical", blacklist=True),
    "v1_no_answer_dedupe+blacklist": dict(per_miner_salt=True, dup_mode="none", blacklist=True),
}


def _copy_run(args):
    name, seed, epochs = args
    c = COPY_CONFIGS[name]
    pool = Pool(E(600, 250), 2000 + seed)
    sn = Subnet(LocalChain(), pool)
    victim = OracleMiner(0.90, pool.truth, seed=seed + 1)
    victim.blacklist_non_validators = c["blacklist"]
    sn.add_miner("victim_oracle_0.90", victim)
    sn.add_miner("relay_copier", RelayCopier(victim, seed=seed + 2))
    sn.add_miner("oracle_0.75", OracleMiner(0.75, pool.truth, seed=seed + 3))
    sn.add_miner("keyword", KeywordMiner(seed + 4))
    sn.add_miner("prior", PriorMiner())
    for i, st in enumerate((0.4, 0.35, 0.25)):
        sn.add_validator(st, ValidatorConfig(per_miner_salt=c["per_miner_salt"], dup_mode=c["dup_mode"]), seed=seed * 10 + i)
    sn.run(epochs)
    sh = sn.shares(10)["incentive"]
    return {"config": name, "seed": seed, "shares": {sn.tags[u]: x for u, x in sh.items()}}


def copying():
    seeds = list(range(E(4, 2)))
    runs = _pmap(_copy_run, [(n, s, E(25, 12)) for n in COPY_CONFIGS for s in seeds])
    out = {"kind": "SIMULATED", "configs": {k: dict(v) for k, v in COPY_CONFIGS.items()}, "results": {}}
    for n in COPY_CONFIGS:
        rs = [r for r in runs if r["config"] == n]
        tags = rs[0]["shares"].keys()
        out["results"][n] = {t: _ms([r["shares"][t] for r in rs]) for t in tags}
    return out


# ------------------------------------------------------------------------------------------- E4 sybil
def _sybil_run(args):
    k, mode, eps, seed, epochs = args
    pool = Pool(E(600, 250), 3000 + seed)
    sn = Subnet(LocalChain(), pool)
    model = reference_model()
    base = LearnedMiner(model, seed=seed)
    for i in range(k):
        m = LearnedMiner(model, seed=seed * 100 + i) if eps == 0 else NoisyClone(base, eps, seed=seed * 100 + i)
        sn.add_miner(f"sybil_{i}", m)
    sn.add_miner("oracle_0.80", OracleMiner(0.80, pool.truth, seed=seed + 7))
    sn.add_miner("oracle_0.60", OracleMiner(0.60, pool.truth, seed=seed + 8))
    sn.add_miner("keyword", KeywordMiner(seed + 9))
    per_miner = mode != "zero_exact"
    for i, st in enumerate((0.4, 0.35, 0.25)):
        sn.add_validator(st, ValidatorConfig(per_miner_salt=per_miner, dup_mode=mode), seed=seed * 10 + i)
    sn.run(epochs)
    sh = sn.shares(10)["incentive"]
    syb = sum(x for u, x in sh.items() if sn.tags[u].startswith("sybil_"))
    raw = [sn.validators[0].last_round["raw"][u] for u in sn.miners if sn.tags[u].startswith("sybil_")]
    return {"k": k, "mode": mode, "eps": eps, "seed": seed, "operator_share": syb, "clone_raw_score": float(np.mean(raw)),
            "others": {sn.tags[u]: x for u, x in sh.items() if not sn.tags[u].startswith("sybil_")}}


def sybil():
    seeds = list(range(E(3, 1)))
    ep = E(20, 10)
    ks = E((1, 2, 4, 8), (1, 4))
    modes = ("none", "zero_exact", "split_canonical", "earliest_canonical")
    args = [(k, m, 0.0, s, ep) for k in ks for m in modes for s in seeds]
    epss = E((0.02, 0.05, 0.1, 0.2, 0.4), (0.05, 0.2))
    args += [(4, "earliest_canonical", e, s, ep) for e in epss for s in seeds]
    runs = _pmap(_sybil_run, args)
    out = {"kind": "SIMULATED", "operator_model": "reference learned miner (identical model on k hotkeys)", "by_k": {}, "noise": {}}
    for m in modes:
        out["by_k"][m] = {str(k): _ms([r["operator_share"] for r in runs if r["k"] == k and r["mode"] == m and r["eps"] == 0]) for k in ks}
    for e in epss:
        rs = [r for r in runs if r["eps"] == e]
        out["noise"][str(e)] = {"operator_share": _ms([r["operator_share"] for r in rs]), "clone_raw_score": _ms([r["clone_raw_score"] for r in rs])}
    base = [r for r in runs if r["k"] == 4 and r["mode"] == "earliest_canonical" and r["eps"] == 0]
    out["noise"]["0"] = {"operator_share": _ms([r["operator_share"] for r in base]), "clone_raw_score": _ms([r["clone_raw_score"] for r in base])}
    return out


# ------------------------------------------------------------------------------------------- E4b independent twins
@lru_cache(maxsize=1)
def twin_model():
    """A second, independently trained reference-style model (disjoint training data and seeds)."""
    return train_learned(make_pool(2400, 21), make_pool(400, 22), seed=1, perturb_fn=lambda t, r: perturb(t, r))


def _twin_run(args):
    mode, seed, epochs = args
    pool = Pool(E(600, 250), 3500 + seed)
    sn = Subnet(LocalChain(), pool)
    sn.add_miner("learned_A", LearnedMiner(reference_model(), seed=seed))
    sn.add_miner("learned_B(independent)", LearnedMiner(twin_model(), seed=seed + 50))
    sn.add_miner("oracle_0.80", OracleMiner(0.80, pool.truth, seed=seed + 7))
    sn.add_miner("keyword", KeywordMiner(seed + 9))
    for i, st in enumerate((0.4, 0.35, 0.25)):
        sn.add_validator(st, ValidatorConfig(per_miner_salt=mode != "zero_exact", dup_mode=mode), seed=seed * 10 + i)
    linked = 0; rounds = 0

    def on_epoch(s, e):
        nonlocal linked, rounds
        lr = s.validators[0].last_round
        if lr:
            rounds += 1
            if mode == "zero_exact":   # zero_exact reports the zeroed uids as singletons
                flagged = {s.tags[c[0]] for c in lr["clusters"]}
                linked += flagged >= {"learned_A", "learned_B(independent)"}
            else:
                linked += any(set(s.tags[u] for u in c) >= {"learned_A", "learned_B(independent)"} for c in lr["clusters"])
    sn.run(epochs, on_epoch=on_epoch)
    sh = sn.shares(10)["incentive"]
    return {"mode": mode, "seed": seed, "shares": {sn.tags[u]: x for u, x in sh.items()}, "link_rate": linked / max(rounds, 1)}


def twins():
    seeds = list(range(E(3, 1)))
    modes = ("none", "zero_exact", "split_canonical", "earliest_canonical")
    runs = _pmap(_twin_run, [(m, s, E(20, 10)) for m in modes for s in seeds])
    return {"kind": "SIMULATED", "setup": "two honest miners with independently trained models (different data, different seeds) that converge on the same answers",
            "results": {m: {"shares": {t: _ms([r["shares"][t] for r in runs if r["mode"] == m]) for t in runs[0]["shares"]},
                            "link_rate": _ms([r["link_rate"] for r in runs if r["mode"] == m])} for m in modes}}


# ------------------------------------------------------------------------------------------- E5 memorisation
def _mem_run(args):
    pert, refresh, leak, seed, epochs = args
    pool = Pool(E(500, 200), 4000 + seed, perturb_families=ALL_FAMILIES if pert else ())
    rng = np.random.default_rng(seed)
    items = list(pool.items.values())
    leaked = [items[i] for i in rng.choice(len(items), size=int(leak * len(items)), replace=False)]
    sn = Subnet(LocalChain(), pool)
    sn.add_miner("exact_memorizer", ExactMemorizer(leaked))
    sn.add_miner("fuzzy_memorizer", FuzzyMemorizer(leaked))
    sn.add_miner("learned", LearnedMiner(reference_model(), seed=seed))
    sn.add_miner("oracle_0.80", OracleMiner(0.80, pool.truth, seed=seed + 5))
    sn.add_miner("keyword", KeywordMiner(seed + 6))
    for i, st in enumerate((0.5, 0.3, 0.2)):
        sn.add_validator(st, ValidatorConfig(), seed=seed * 10 + i)
    sn.run(epochs, refresh=refresh)
    sh = sn.shares(5)["incentive"]
    v0 = sn.validators[0]
    return {"pert": pert, "refresh": refresh, "leak": leak, "seed": seed,
            "shares": {sn.tags[u]: x for u, x in sh.items()}, "acc": {sn.tags[u]: v0.last_round["acc"][u] for u in sn.miners}}


def memorization():
    seeds = list(range(E(3, 1)))
    ep = E(30, 12)
    grid = [(p, r, l) for p in (0, 1) for r in (0.0, 0.1) for l in (0.5, 1.0)]
    runs = _pmap(_mem_run, [(p, r, l, s, ep) for (p, r, l) in grid for s in seeds])
    out = {"kind": "SIMULATED", "epochs": ep, "note": "leak = fraction of the validator pool the attacker copied at epoch 0; "
           "refresh = fraction of the pool replaced with fresh items each epoch", "results": []}
    for (p, r, l) in grid:
        rs = [x for x in runs if (x["pert"], x["refresh"], x["leak"]) == (p, r, l)]
        out["results"].append({"perturbation": bool(p), "refresh": r, "leak": l,
                               "shares": {t: _ms([x["shares"][t] for x in rs]) for t in rs[0]["shares"]},
                               "final_acc": {t: _ms([x["acc"][t] for x in rs]) for t in rs[0]["acc"]}})
    return out


# ------------------------------------------------------------------------------------------- E6 weight copying
def _wc_run(args):
    period, drift, seed, epochs, lazy = args
    pool = Pool(300, 5000 + seed, perturb_families=())
    sn = Subnet(LocalChain(commit_reveal_period=period), pool)
    rng = np.random.default_rng(seed)
    oracles = []
    for i in range(8):
        m = OracleMiner(float(rng.uniform(0.3, 0.95)), pool.truth, seed=seed * 100 + i)
        oracles.append(m); sn.add_miner(f"m{i}", m)
    for i, st in enumerate((0.3, 0.3, 0.2)):
        sn.add_validator(st, ValidatorConfig(per_miner_salt=False, dup_mode="none", batch=32, ema_alpha=0.5), seed=seed * 10 + i)
    dev = sn.add_validator(0.2, ValidatorConfig(strategy="lazy_uniform" if lazy else "weight_copier"), seed=seed * 10 + 9)

    def on_epoch(s, e):
        for m in oracles:
            if rng.random() < drift:
                m.skill = float(rng.uniform(0.3, 0.95))
    sn.run(epochs, on_epoch=on_epoch)
    h = sn.chain.history[10:]
    honest = [v.uid for v in sn.validators if v.uid != dev.uid]
    stake = {n.uid: n.stake for n in sn.chain.neurons}
    dps_dev = np.mean([r["dividends"][dev.uid] / stake[dev.uid] for r in h])
    dps_h = np.mean([np.mean([r["dividends"][u] / stake[u] for u in honest]) for r in h])
    vt_dev = np.mean([r["vtrust"][dev.uid] for r in h]); vt_h = np.mean([np.mean([r["vtrust"][u] for u in honest]) for r in h])
    return {"period": period, "drift": drift, "seed": seed, "lazy": lazy, "ratio": float(dps_dev / dps_h),
            "vtrust_dev": float(vt_dev), "vtrust_honest": float(vt_h)}


def weight_copying():
    seeds = list(range(E(4, 2)))
    ep = E(70, 30)
    periods = (0, 1, 2, 3)
    drifts = (0.0, 0.05, 0.2, 0.5)
    args = [(p, d, s, ep, False) for p in periods for d in drifts for s in seeds]
    args += [(0, d, s, ep, True) for d in (0.0, 0.2) for s in seeds]
    runs = _pmap(_wc_run, args)
    out = {"kind": "SIMULATED", "metric": "copier dividends-per-stake / honest validators' dividends-per-stake (1.0 = copying is as good as validating)",
           "drift_meaning": "per-epoch probability that each miner's quality is re-drawn", "copier": {}, "lazy_uniform": {}}
    for p in periods:
        out["copier"][str(p)] = {str(d): {"ratio": _ms([r["ratio"] for r in runs if not r["lazy"] and r["period"] == p and r["drift"] == d]),
                                          "vtrust": _ms([r["vtrust_dev"] for r in runs if not r["lazy"] and r["period"] == p and r["drift"] == d])}
                                 for d in drifts}
    for d in (0.0, 0.2):
        out["lazy_uniform"][str(d)] = {"ratio": _ms([r["ratio"] for r in runs if r["lazy"] and r["drift"] == d])}
    return out


# ------------------------------------------------------------------------------------------- E7 collusion
def _col_run(args):
    x, seed, epochs, kappa = args
    pool = Pool(300, 6000 + seed, perturb_families=())
    sn = Subnet(LocalChain(kappa=kappa), pool)
    rng = np.random.default_rng(seed)
    for i in range(6):
        sn.add_miner(f"m{i}", OracleMiner(float(rng.uniform(0.5, 0.95)), pool.truth, seed=seed * 100 + i))
    target = sn.add_miner("colluder_miner(prior)", PriorMiner())
    hs = [(1 - x) / 3] * 3
    for i, st in enumerate(hs):
        sn.add_validator(st, ValidatorConfig(per_miner_salt=False, dup_mode="none", batch=32), seed=seed * 10 + i)
    col = [sn.add_validator(x / 2, ValidatorConfig(strategy="colluder", collude_target=target, collude_boost=0.5,
                                                   per_miner_salt=False, dup_mode="none", batch=32), seed=seed * 10 + 5 + i) for i in range(2)]
    sn.run(epochs)
    h = sn.chain.history[10:]
    stake = {n.uid: n.stake for n in sn.chain.neurons}
    share = float(np.mean([r["incentive"][target] for r in h]))
    cu = [c.uid for c in col]; hu = [v.uid for v in sn.validators if v.uid not in cu]
    dps_c = np.mean([np.mean([r["dividends"][u] / stake[u] for u in cu]) for r in h])
    dps_h = np.mean([np.mean([r["dividends"][u] / stake[u] for u in hu]) for r in h])
    return {"x": x, "seed": seed, "kappa": kappa, "target_share": share, "div_ratio": float(dps_c / dps_h)}


def collusion():
    seeds = list(range(E(3, 1)))
    xs = (0.1, 0.2, 0.3, 0.4, 0.45, 0.55, 0.6, 0.7)
    runs = _pmap(_col_run, [(x, s, E(40, 20), 0.5) for x in xs for s in seeds])
    return {"kind": "SIMULATED", "setup": "colluding validators (combined stake x) put 50% of their weight on a worthless miner (reports the prior)",
            "kappa": 0.5, "results": {str(x): {"target_share": _ms([r["target_share"] for r in runs if r["x"] == x]),
                                                 "colluder_dividend_ratio": _ms([r["div_ratio"] for r in runs if r["x"] == x])} for x in xs}}


# ------------------------------------------------------------------------------------------- E8 proper scoring
def proper_scoring():
    """Expected per-item score of a miner whose top label is right 80% of the time, reporting tempered
    probabilities p_T ~ p^(1/T). Exact expectation (no sampling)."""
    skill = 0.8
    Ts = [0.1, 0.25, 0.5, 0.75, 1.0, 1.5, 2.0, 4.0, 10.0]
    rows = []
    for T in Ts:
        p = np.full(4, (1 - skill) / 3); p[0] = skill   # reported on its top pick (index 0 wlog)
        q = p ** (1 / T); q /= q.sum()
        # truth is top pick w.p. skill, otherwise uniform over the other 3
        exp_brier = skill * (1 - SC.brier(q, 0) / 2) + sum((1 - skill) / 3 * (1 - SC.brier(q, k) / 2) for k in (1, 2, 3))
        exp_lin = skill * q[0] + sum((1 - skill) / 3 * q[k] for k in (1, 2, 3))
        exp_acc = skill
        rows.append({"T": T, "reported_top_prob": float(q[0]), "brier_score": float(exp_brier), "linear_score": float(exp_lin), "accuracy_score": exp_acc})
    best_b = max(rows, key=lambda r: r["brier_score"])["T"]
    best_l = max(rows, key=lambda r: r["linear_score"])["T"]
    return {"kind": "EXACT (analytic expectation)", "skill": skill, "rows": rows, "argmax_T_brier": best_b, "argmax_T_linear": best_l,
            "note": "T<1 = overconfident, T>1 = underconfident. Brier (proper) peaks at the honest T=1; the linear score p[y] "
                    "(improper) rewards maximal overconfidence; accuracy ignores confidence entirely."}


# ------------------------------------------------------------------------------------------- E9 localnet trace
def localnet_trace():
    """One short end-to-end run with full metagraph snapshots (for the dashboard's 'Local subnet' page)."""
    pool = Pool(E(500, 200), 77)
    sn = Subnet(LocalChain(commit_reveal_period=1), pool)
    for tag, m in _build_field(pool, 0).items():
        sn.add_miner(tag, m)
    for i, st in enumerate((0.4, 0.3, 0.2)):
        sn.add_validator(st, ValidatorConfig(), seed=i)
    sn.add_validator(0.1, ValidatorConfig(strategy="weight_copier"), seed=9)
    snaps = []
    for e in range(E(16, 8)):
        sn.run(1, refresh=0.02)
        mg = sn.chain.metagraph()
        snaps.append({"epoch": mg["epoch"], "neurons": [{k: n[k] for k in ("uid", "hotkey", "role", "stake", "tag", "incentive", "dividends")} for n in mg["neurons"]],
                      "weights": {str(v): {str(u): round(x, 4) for u, x in w.items()} for v, w in sn.chain.visible_weights().items()}})
    v0 = sn.validators[0].last_round
    return {"kind": "SIMULATED", "commit_reveal_period": 1, "snapshots": snaps,
            "last_round": {"raw": {sn.tags[u]: x for u, x in v0["raw"].items()}, "acc": {sn.tags[u]: x for u, x in v0["acc"].items()},
                           "clusters": [[sn.tags[u] for u in c] for c in v0["clusters"]], "ref": v0["ref"]},
            "emissions_total": {(sn.tags.get(u) or sn.chain.neurons[u].tag + f"#{u}"): x for u, x in sn.chain.emissions.items()}}
