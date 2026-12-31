"""Offline audit of the capped Phase 4.3 run. No simulation or optimizer steps."""
import argparse
from collections import Counter
import json
from pathlib import Path

import numpy as np
import torch

from training.checkpoint import load, restore
from training.config import Config
from training.evaluate import learner
from .phase43 import PRIMARY, STUDY, PANEL, policy
from .phase43_report import read, panel


def audit_replay(agent, actions):
    n = agent.steps
    assert n == len(actions) == agent.replay.size
    data = {key: value[:n] for key, value in agent.replay.data.items()}
    assert data["mask"][np.arange(n), data["action"]].all()
    assert data["next_mask"][data["bootstrap"]].any(axis=1).all()
    assert (data["forced"] == (data["mask"].sum(axis=1) == 1)).all()
    assert all(np.isfinite(values).all() for values in data.values())
    last, seeds = {}, set()
    for i, row in enumerate(actions):
        assert int(row["step"]) == i+1
        assert agent.cfg.scenarios[data["scenario"][i]] == row["scenario"]
        for name, key in (("action", "requested"), ("executed", "executed"),
                          ("intervention", "override"), ("forced", "forced")):
            assert data[name][i] == int(row[key])
        assert data["elapsed"][i] == float(row["duration"])
        for key in ("bootstrap", "truncated"):
            assert data[key][i] == (row[key] == "True")
        worker, seed = int(row["worker"]), int(row["seed"])
        prev = last.get(worker)
        if prev is not None and not data["truncated"][prev]:
            assert actions[prev]["seed"] == row["seed"]
            for key in ("state", "mask"):
                assert np.array_equal(data["next_"+key][prev], data[key][i])
        else:
            assert 10000 <= seed < 20000 and seed not in seeds
            seeds.add(seed)
        last[worker] = i
    assert not data["terminated"].any()
    assert data["bootstrap"][~data["truncated"]].all()
    return dict(episodes_started=len(seeds), completed=int(data["truncated"].sum()),
                forced=int(data["forced"].sum()), locked_cutoffs=int((~data["bootstrap"]).sum()),
                interventions=int(data["intervention"].sum()), seconds=float(data["elapsed"].sum()))


@torch.no_grad()
def audit(root, matrix=None):
    saved = load(root/"latest.pt")
    cfg = Config(**saved["config"])
    agent = learner(cfg, "cpu")
    progress = restore(agent, saved)
    assert agent.steps == cfg.budget == 50000
    updates = read(root, "updates")
    assert agent.updates == len(updates) == 12001 and agent.syncs == 12
    assert [int(r["step"]) for r in updates] == list(range(2000, 50001, 4))
    assert all(np.isfinite(float(v)) for row in updates for v in row.values())
    results = audit_replay(agent, read(root, "actions"))
    assert progress["forced"] == results["forced"]
    assert progress["seconds"] == results["seconds"]
    assert progress["episodes"] == results["completed"]
    states = torch.from_numpy(agent.replay.data["state"][:agent.steps:100])
    for label in ("latest", "final"):
        copy = policy(root/(label+"-model.pt"))
        assert torch.equal(agent.online(states), copy.online(states))
    history = read(root, "validation")
    curve = panel(history)
    assert [r["step"] for r in curve] == list(range(0, 50001, 5000))
    best = min(curve, key=lambda r: r["mean_inclusive_s"])
    assert best["step"] == progress["best_step"]
    assert abs(best["mean_inclusive_s"]-progress["best"]) < 1e-8
    final = {"best": best["step"], "final": agent.steps}
    if cfg.algorithm == "double_dqn":
        prefix = "exact_" if cfg.exact else "double_"
        final = {prefix+k: v for k, v in final.items()}
    for data, checkpoints in ((read(STUDY, "initial"), {"initial": 0}),
                              (matrix if matrix is not None else read(STUDY, "final"), final)):
        seen = set()
        for row in data:
            if (row["side"] != "total" or row["seed"] != "20000" or row["scenario"] not in PANEL
                    or row["controller"] not in checkpoints):
                continue
            seen.add((row["controller"], row["scenario"]))
            expected = next(r for r in history if int(r["step"]) == checkpoints[row["controller"]]
                            and r["scenario"] == row["scenario"])
            assert expected["demand_sha256"] == row["demand_sha256"]
            for key in ("mean_inclusive_s", "crossed", "fairness_overrides", "supervised"):
                assert float(expected[key]) == float(row[key]), (row["scenario"], key)
        assert len(seen) == len(checkpoints)*len(PANEL)
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=PRIMARY)
    print(json.dumps(audit(parser.parse_args().root), indent=2))
