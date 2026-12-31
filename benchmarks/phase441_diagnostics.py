"""Offline diagnostics from stored replay, actual update samples and validation rows."""
from collections import defaultdict
from dataclasses import replace
import json
from statistics import fmean

import numpy as np
import torch

from junctioniq.common.catalog import NAMES
from training.checkpoint import load
from training.config import Config
from training.diagnostics import SAMPLE
from .phase43 import PRIMARY, STUDY, PANEL, export
from .phase43_audit import audit
from .phase43_report import read, plot, panel
from .phase441 import ROOT
from .phase441_report import distribution


def paired_initialization():
    a, b = (load(root/"initial-model.pt") for root in (PRIMARY, ROOT))
    assert replace(Config(**a["config"]), algorithm="double_dqn") == Config(**b["config"])
    assert all(torch.equal(t, b["online"][k]) for k, t in a["online"].items())
    first, second = (read(root, "validation") for root in (PRIMARY, ROOT))
    assert len(first) == len(second) == 55
    for left, right in zip(first, second):
        for k in ("step", "scenario", "seed", "demand_sha256"):
            assert left[k] == right[k]
        if left["step"] == "0":
            assert all(left[k] == right[k] for k in left if k != "controller")


def statistics(samples, actions, root=ROOT):
    records = []
    for source, data in (("replay", load(root/"latest.pt")["replay"][1]), ("sample", samples)):
        hold = np.asarray(data["action"]) == 0
        forced = np.asarray(data["forced"], dtype=bool)
        many = np.asarray(data["elapsed"]) > 1
        groups = {"all": np.ones_like(hold), "hold": hold, "switch": ~hold,
                  "forced": forced, "free": ~forced, "multi": many, "short": ~many}
        fields = ["elapsed", "reward"]
        if source == "sample":
            fields.extend(["td", "target", "gap"])
            boot = samples["bootstrap"].astype(bool)
            groups.update(bootstrap=boot, disagree=boot & samples["disagree"].astype(bool))
        for group, selected in groups.items():
            if not selected.any():
                continue
            for k in fields:
                values = np.asarray(data[k])[selected]
                records.append(dict(source=source, group=group, metric=k,
                                    **distribution(values), mean_abs=float(np.abs(values).mean())))
    export(root/"distributions.csv", records)
    explored = np.array([int(r["explored"]) for r in actions], bool)
    forced = np.array([int(r["forced"]) for r in actions], bool)
    hold = np.array([int(r["requested"]) == 0 for r in actions])
    export(root/"exploration.csv", [
        dict(mode=mode, status=status, n=int((x & y).sum()), holds=int((x & y & hold).sum()))
        for mode, x in (("random", explored), ("greedy", ~explored))
        for status, y in (("forced", forced), ("free", ~forced))])


def worst(rows, arm):
    by_case = defaultdict(list)
    for r in rows:
        if (r["seed"] == "20000" and r["scenario"] in PANEL and r["controller"] == arm
                and r["side"] != "total" and r["mean_wait_s"]):
            by_case[r["scenario"]].append(float(r["mean_wait_s"]))
    assert len(by_case) == len(PANEL)
    return fmean(max(v) for v in by_case.values())


def history(root):
    updates = read(root, "updates")
    progress = read(root, "progress")
    validation = read(root, "validation")
    actions = read(root, "actions")
    durations = np.array([float(r["duration"]) for r in actions])
    windows = []
    for start in range(0, len(updates), 100):
        block = updates[start:start+100]
        windows.append(dict(step=int(block[-1]["step"]), loss=fmean(float(r["loss"]) for r in block),
                            q=fmean(float(r["q"]) for r in block),
                            td=fmean(float(r["target"])-float(r["q"]) for r in block)))
    monitoring = panel(validation)
    for row in monitoring:
        rows = [r for r in validation if int(r["step"]) == row["step"]]
        row["voluntary"] = 100*sum(int(r["voluntary"]) for r in rows)/sum(
            int(r["completed_greens"]) for r in rows)
        if "eligible" in rows[0]:
            n = sum(int(r["eligible"]) for r in rows)
            row["advantage"] = sum(int(r["eligible"])*float(r["hold_advantage"]) for r in rows)/n
    return dict(updates=windows, progress=progress, validation=monitoring), durations


def curves(samples, matrix):
    names = {key: NAMES[key] for key in ("dqn", "double_dqn")}
    charts = []
    histories = {}
    durations = {}
    for key, root in zip(names, (PRIMARY, ROOT)):
        histories[key], durations[key] = history(root)
    for series, field, title in (
        ("updates", "loss", "Training loss · Huber"),
        ("updates", "q", "Mean predicted Q"),
        ("updates", "td", "Signed TD error · target minus prediction"),
        ("progress", "epsilon", "Exploration probability"),
        ("validation", "mean_inclusive_s", "Inclusive delay per due vehicle (s)"),
        ("validation", "crossed", "Throughput · crossings per 900 s"),
        ("validation", "hold", "HOLD among multiple-action decisions (%)"),
        ("validation", "voluntary", "Voluntary green endings (%)"),
        ("validation", "fair_hour", "Fairness overrides per hour"),
        ("validation", "advantage", "HOLD minus best legal switch (reward units)"),
    ):
        keys = names if field != "advantage" else {"double_dqn": NAMES["double_dqn"]}
        values = defaultdict(dict)
        for key in keys:
            for row in histories[key][series]:
                values[int(row["step"])][key] = row[field]
        charts.append((title, [dict(step=s, **v) for s, v in sorted(values.items())], keys))
    absolute = np.abs(samples["td"]).reshape(-1, 128)
    charts.append(("Mean absolute TD error", [
        dict(step=2000+4*(min(i+100, len(absolute))-1), error=absolute[i:i+100].mean())
        for i in range(0, len(absolute), 100)], {"error": NAMES["double_dqn"]}))
    plot(ROOT/"learning.svg", "Training and greedy monitoring", charts, 50000)
    bins = np.arange(0, max(v.max() for v in durations.values())+.5, .5)
    counts = [dict(step=t, **{k: 100*np.mean(v == t) for k, v in durations.items()}) for t in bins]
    export(ROOT/"duration.csv", counts)
    plot(ROOT/"duration.svg", "Replay duration distribution", [
        ("Transitions by duration (%)", counts, names),
        ("Cumulative frequency (%)", [dict(step=t, **{k: 100*np.mean(v <= t) for k, v in durations.items()})
                                      for t in bins], names)
    ], max(bins), "elapsed seconds")
    initial = worst(read(STUDY, "initial"), "initial")
    rows = [dict(step=0, dqn=initial, double_dqn=initial)]
    for i, label in enumerate(("best", "final"), 1):
        rows.append(dict(step=i, dqn=worst(matrix, label), double_dqn=worst(matrix, "double_"+label)))
    export(ROOT/"worst_wait.csv", rows)
    # Both initial networks and panel masks were identical. Later standard exports
    # exist only at selection and completion, so pair the available measurements.
    initial_gap = histories["double_dqn"]["validation"][0]["advantage"]
    gaps = [dict(step=0, dqn=initial_gap, double_dqn=initial_gap)]
    choices = read(ROOT, "decisions")
    for i, arm in enumerate(("best", "final"), 1):
        def gap(label):
            return fmean(float(r["advantage"]) for r in choices if r["controller"] == label
                         and r["scenario"] in PANEL and r["seed"] == "20000")
        gaps.append(dict(step=i, dqn=gap(arm), double_dqn=gap("double_"+arm)))
    plot(ROOT/"waiting.svg", "Panel · available checkpoints", [
        ("Worst approach mean cumulative wait (s)", rows, names),
        ("HOLD minus best legal switch (reward units)", gaps, names)
    ], 2, "0 initial, 1 selected, 2 final")


def main():
    paired_initialization()
    matrix = read(ROOT, "matrix")
    print(json.dumps(audit(ROOT, matrix), indent=2))
    samples = np.fromfile(ROOT/"samples.bin", dtype=SAMPLE)
    assert (ROOT/"samples.bin").stat().st_size == 12001*128*SAMPLE.itemsize
    assert len(samples) == 12001*128
    assert np.all(samples["gap"] >= -1e-5)
    for k in SAMPLE.names:
        assert np.isfinite(samples[k]).all()
    updates = read(ROOT, "updates")
    np.testing.assert_allclose(samples["td"].reshape(-1, 128).mean(axis=1),
        [float(r["target"])-float(r["q"]) for r in updates], atol=3e-5)
    statistics(samples, read(ROOT, "actions"))
    curves(samples, matrix)


if __name__ == "__main__":
    main()
