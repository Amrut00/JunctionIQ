"""Audit exact returns without loading a simulator or taking a gradient step."""
from collections import defaultdict
import json
from math import fsum, isclose
from pathlib import Path

import numpy as np
import torch

from junctioniq.common.catalog import NAMES
from training.checkpoint import load
from training.diagnostics import SAMPLE
from .phase43 import export
from .phase43_audit import audit
from .phase43_report import plot, read
from .phase441 import ROOT as PRIOR
from .phase441_diagnostics import history, statistics
from .phase441_report import distribution
from .phase442 import ROOT, check_config

RUNS = {"double_dqn": PRIOR, "double_dqn_exact": ROOT}


def check_initial() -> None:
    left, right = (load(root/"initial-model.pt")["online"] for root in RUNS.values())
    assert left.keys() == right.keys() and all(torch.equal(left[k], right[k]) for k in left)
    baseline, exact = (read(root, "validation") for root in RUNS.values())
    assert len(baseline) == len(exact) == 55
    for a, b in zip(baseline, exact):
        assert all(a[k] == b[k] for k in ("step", "scenario", "seed", "demand_sha256"))
        if a["step"] == "0":
            assert a == b


def reconcile(actions: list[dict], episodes: list[dict], replay: np.ndarray) -> None:
    """Every raw cost must reconcile to the simulator, every stored reward to the exact return."""
    by_seed = defaultdict(list)
    for r in actions:
        by_seed[r["seed"]].append(float(r["raw_reward"]))
    if len(by_seed) != len(episodes):
        raise ValueError("Missing episode totals")
    for row in episodes:
        total = fsum(by_seed.pop(row["seed"]))
        if (not isclose(total, float(row["reward"]), abs_tol=1e-8)
                or not isclose(-100*total, float(row["inclusive_delay_s"]), abs_tol=1e-6)):
            raise ValueError("Operational accounting mismatch")
    exact = np.array([float(r["exact_reward"]) for r in actions], dtype=np.float32)
    np.testing.assert_array_equal(exact, replay)
    changed = {int(r["worker"]) for r in actions
               if float(r["exact_reward"]) > float(r["raw_reward"])+1e-8}
    if changed != set(range(4)):
        raise ValueError("No discount evidence for one or more collectors")


def timing_rows(actions: list[dict]) -> list[dict]:
    dt = np.array([float(r["duration"]) for r in actions])
    hold = np.array([int(r["requested"]) == 0 for r in actions])
    raw = np.array([float(r["raw_reward"]) for r in actions])
    exact = np.array([float(r["exact_reward"]) for r in actions])
    if not (np.isfinite(exact).all() and (raw <= exact+1e-10).all() and (exact <= 0).all()):
        raise ValueError("Invalid discounted cost")
    groups = {"hold": hold, "switch": ~hold, "hold_1s": hold & (dt == 1),
              "switch_19s": ~hold & (dt == 19), "over_19s": dt > 19}
    rows = []
    for name, idx in groups.items():
        if idx.any():
            delta = exact[idx]-raw[idx]
            cost = -raw[idx].sum()
            rows.append(dict(group=name, elapsed_s=dt[idx].mean(), raw=raw[idx].mean(),
                             exact=exact[idx].mean(), cost_reduction_pct=100*delta.sum()/cost if cost else None,
                             **distribution(delta)))
    return rows


def audit_rewards() -> None:
    actions = read(ROOT, "actions")
    saved = load(ROOT/"latest.pt")
    replay = saved["replay"][1]["reward"].numpy()
    reconcile(actions, read(ROOT, "episodes")+read(ROOT, "partial"), replay)
    prior = read(PRIOR, "actions")
    warmup = saved["config"]["warmup"]
    assert all(a[k] == b[k] for a, b in zip(prior[:warmup], actions[:warmup]) for k in a)
    raw = np.array([float(r["raw_reward"]) for r in actions[:warmup]], dtype=np.float32)
    np.testing.assert_array_equal(raw, load(PRIOR/"latest.pt")["replay"][1]["reward"][:warmup].numpy())
    checks = read(PRIOR, "discount")
    for ref in checks:
        actual = actions[int(ref["step"])-1]
        assert all(actual[k] == ref[k] for k in ("scenario", "worker", "seed"))
        assert actual["requested"] == ref["action"]
        assert all(isclose(float(actual[k+"_reward"]), float(ref[k]), abs_tol=1e-10)
                   for k in ("raw", "exact"))
    print("Matched historical half-step returns", len(checks))
    export(ROOT/"timing.csv", timing_rows(actions))


def sample_rows(root: Path, key: str) -> list[dict]:
    path = root/"samples.bin"
    assert path.stat().st_size == 12001*128*SAMPLE.itemsize
    draws = np.fromfile(path, dtype=SAMPLE)
    if root == ROOT:
        statistics(draws, read(root, "actions"), root)
    assert all(np.isfinite(draws[k]).all() for k in SAMPLE.names)
    assert np.all(draws["gap"] >= -1e-5)
    updates = read(root, "updates")
    # Logged TD error is target minus predicted Q. Recover Q to float32 precision.
    q = draws["target"]-draws["td"]
    np.testing.assert_allclose(q.reshape(-1, 128).mean(axis=1),
                               [float(r["q"]) for r in updates], atol=3e-5)
    boot = draws["bootstrap"].astype(bool)
    hold = draws["action"] == 0
    groups = {"hold": hold, "switch": ~hold, "bootstrap": boot}
    rows = []
    for group, mask in groups.items():
        fields = ("gap", "disagree") if group == "bootstrap" else ("reward", "elapsed", "q", "td", "target")
        for field in fields:
            values = (q if field == "q" else draws[field])[mask]
            rows.append(dict(controller=key, group=group, metric=field,
                             mean_abs=np.mean(np.abs(values), dtype=np.float64), **distribution(values)))
    return rows


def curves() -> None:
    names = {k: NAMES[k] for k in RUNS}
    runs = {k: history(root)[0] for k, root in RUNS.items()}
    panel = [dict(controller=k, **row) for k, run in runs.items() for row in run["validation"]]
    export(ROOT/"panel.csv", panel)
    charts = []
    for series, field, label in (
        ("updates", "loss", "Huber loss"), ("updates", "q", "Mean predicted Q"),
        ("updates", "td", "Mean signed TD error"), ("progress", "epsilon", "Exploration probability"),
        ("validation", "mean_inclusive_s", "Delay per due vehicle (s)"),
        ("validation", "crossed", "Crossings per 900 s"),
        ("validation", "advantage", "HOLD advantage (reward units)"),
        ("validation", "hold", "HOLD among multiple-action choices (%)"),
        ("validation", "voluntary", "Voluntary endings (%)"),
        ("validation", "supervised", "Supervisor endings (%)"),
        ("validation", "fair_hour", "Fairness overrides per hour"),
        ("validation", "transition_s", "Transition overhead (s)"),
    ):
        points = defaultdict(dict)
        for k, run in runs.items():
            for r in run[series]:
                points[int(r["step"])][k] = r[field]
        if any(set(values) != set(names) for values in points.values()):
            raise ValueError("Mismatched learning curves")
        charts.append((label, [dict(step=t, **v) for t, v in sorted(points.items())], names))
    plot(ROOT/"learning.svg", "Exact interval discounting · training and monitoring", charts, 50000)


def main():
    check_config()
    check_initial()
    print(json.dumps(audit(ROOT, read(ROOT, "matrix")), indent=2))
    audit_rewards()
    export(ROOT/"paired_samples.csv", [row for k, path in RUNS.items() for row in sample_rows(path, k)])
    curves()


if __name__ == "__main__":
    main()
