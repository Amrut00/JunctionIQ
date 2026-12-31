"""Rebuild checked Phase 4.4.5 tables without invoking training or SUMO."""
from collections import Counter
import csv
from hashlib import sha256
import json
from statistics import fmean
from xml.etree import ElementTree as ET

import numpy as np

from benchmarks.refinement_panel import (ALL, MODELS, PRIMARY, PROFILES, REFINED, ROOT, SEEDS,
                                         SENSORS, WRAPPER, arms, demand, panel, path)
from benchmarks.refinement_stats import (DELAY, FAIR, FAMILIES, STUDENTS, WORST, cube,
                                         distribution, paired, select)
from junctioniq.simulation.actuated import profile
from training.demonstrations import manifest

LABELS = {"native": "V1", "saturation": "V5", "legal": "Legal-HOLD", "queue": "Queue"}
TRAFFIC = {DELAY: "Delay", "throughput_vph": "veh/h", "p95_wait_s": "P95", "max_wait_s": "Max",
           "pending": "Pending", "pending_vehicle_s": "Pending veh-s", "peak_queue": "Peak Q",
           "missed": "Misses", WORST: "Worst"}
CONTROL = {FAIR: "Fair/h", "voluntary_pct": "Voluntary %", "safety_overrides": "Safety",
           "deadlines": "Deadlines", "policy_us": "µs", "error": "Disagree %"}
METRICS = {**TRAFFIC, **CONTROL}


def label(key):
    if key in LABELS:
        return LABELS[key]
    return key.replace("new-", "3.1-")


def digest(file):
    return sha256(file.read_bytes()).hexdigest()


def verify_round():
    info = json.loads((ROOT/"round.json").read_text())
    expert = ROOT.parent/"expert443"
    old = manifest(expert)
    if (info["sha256"] != digest(ROOT/"round.npz")
            or info["original"] != digest(expert/"manifest.json")):
        raise ValueError("Dataset changed")
    seen = set(info["excluded"]) | {e["seed"] for e in old["episodes"]}
    with np.load(ROOT/"round.npz", allow_pickle=False) as d:
        if len(d["y"]) != sum(ep["count"] for ep in info["episodes"]):
            raise ValueError("Incorrect aggregation count")
    for ep in info["episodes"]:
        _, routes = profile(ep["scenario"], ep["seed"], 900)
        if ep["seed"] in seen or sha256(ET.tostring(routes)).hexdigest() != ep["demand"]:
            raise ValueError("Aggregation provenance mismatch")
        seen.add(ep["seed"])
    if seen.intersection(SEEDS):
        raise ValueError("Demand overlap")


def checked():
    verify_round()
    models = {k: digest((ROOT if k in REFINED else ROOT.parent/"imitation444") /
                        k.removeprefix("new-")/"best.pt") for k in MODELS+REFINED}
    records, events = {}, {}
    for n, s in panel():
        _, xml = demand(n, s)
        expected = sha256(xml).hexdigest()
        for k in arms(n, s):
            key = n, s, k
            data = json.loads(path(*key).read_text())
            t = data["row"]
            family = k.split("-", 1)[1] if k.startswith(("every-", "noise-", "gap-")) else k
            if ((t["scenario"], t["seed"], t["controller"]) != key
                    or t["demand_sha256"] != expected or data.get("model") != models.get(family)
                    or t["transition_s"]+t["green_s"] != 900
                    or any(t[m] for m in ("collisions", "teleports", "unaccounted", "uncleared"))
                    or (k != "native" and t["deadlines"])):
                raise ValueError(("Investigate case", key))
            counts = Counter(data.get("counts", {}))
            accepted = sum(counts[v] for v in ("agreement", "miss", "repeat", "extra", "destination"))
            t["error"] = 100*(1-counts["agreement"]/accepted) if accepted else None
            t["policy_us"] = t.get("policy_us")
            if k == "native":
                t.update(voluntary_pct=None, fair_hour=None, safety_overrides=None)
            records[key], events[key] = t, counts
    return records, events


def fmt(v):
    if v is None:
        return "—"
    if isinstance(v, (float, np.floating)):
        return f"{v:.3f}"
    return str(v)


def table(lines, title, headings, rows):
    lines.extend([title, "", "| "+" | ".join(headings)+" |", "|"+" --- |"*len(headings)])
    for row in rows:
        if len(row) != len(headings):
            raise ValueError(row)
        lines.append("| "+" | ".join(map(fmt, row))+" |")
    lines.append("")


def averages(records, fields):
    return [fmean(values) if (values := [r[f] for r in records if r.get(f) is not None]) else None
            for f in fields]


def traffic(lines, records, heading, names, seeds, groups):
    lines.append("## "+heading)
    for fields in (TRAFFIC, CONTROL):
        table(lines, "", ["Arm", *fields.values()], [
            [label(k), *averages([records[n, s, arm] for n in names for s in seeds for arm in group], fields)]
            for k, group in groups.items()])


def statistics(lines, records):
    headings = ["Contrast", "Mean", "Median", "SD", "2.5%", "97.5%", "Higher", "Equal", "Lower"]
    comparisons = [(k, None) for k in FAMILIES] + [(k, v) for k in STUDENTS for v in ("V1", "V5")]
    comparisons.extend([("3.1-B", "B"), ("3.1-C", "C"), ("C", "B"), ("3.1-C", "3.1-B")])
    for metric in TRAFFIC | CONTROL:
        rows = []
        for k, ref in comparisons:
            values = paired(records, k, metric, ref)
            if not np.isfinite(values).all():
                continue
            counts = [int((values > 0).sum()), int((values == 0).sum()), int((values < 0).sum())]
            rows.append([k+(" minus "+ref if ref else ""), *distribution(values),
                         *(counts if ref else ["—"]*3)])
        table(lines, "### "+METRICS[metric], headings, rows)
    rows = []
    for k in STUDENTS:
        a, b = cube(records, FAMILIES[k], DELAY).transpose(2, 0, 1)
        rows.append([k, a.mean(), b.mean(), *distribution(b-a)])
    table(lines, "### Learner initialization (123 minus 42)", ["Arm", "42", "123", *headings[1:6]], rows)
    table(lines, "### Mean delay by scenario", ["Profile", *FAMILIES], [
        [n, *[paired(records, k, DELAY)[:, i].mean() for k in FAMILIES]] for i, n in enumerate(PRIMARY)])
    for k, ref in (("3.1-B", "B"), ("3.1-C", "C")):
        table(lines, f"### {k} minus {ref} by scenario", ["Profile", *METRICS.values()], [
            [n, *[paired(records, k, m, ref)[:, i].mean() for m in METRICS]] for i, n in enumerate(PRIMARY)])
    with (ROOT/"paired.csv").open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["scenario", "seed", "student", "reference", *METRICS])
        for k in MODELS+REFINED:
            for ref in ("native", "saturation", *([k[4:]] if k in REFINED else [])):
                for name in PRIMARY:
                    for seed in SEEDS:
                        a, b = records[name, seed, k], records[name, seed, ref]
                        writer.writerow([name, seed, k, ref, *[
                            a[m]-b[m] if a.get(m) is not None and b.get(m) is not None else None
                            for m in METRICS]])


def diagnostics(lines, records, events):
    groups = {k: (k,) for k in ("native", "saturation", *MODELS, *WRAPPER)}
    traffic(lines, records, "Scheduling subset", PRIMARY, SEEDS[:2], groups)
    rows = []
    for k in MODELS:
        total = Counter()
        for n in PRIMARY:
            for s in SEEDS[:2]:
                total.update(events[n, s, "every-"+k])
        changes = [fmean(records[n, s, "every-"+k][m]-records[n, s, k][m]
                         for n in PRIMARY for s in SEEDS[:2]) for m in (DELAY, WORST, FAIR)]
        rows.append([k, total["review"], total["off_clock"], total["off_switch"], *changes])
    table(lines, "Every second minus scheduled", ["Arm", "Reviews", "Off-clock", "Off switches",
                                                 "Δ delay", "Δ worst", "Δ fair/h"], rows)
    for n in PROFILES[10:]:
        traffic(lines, records, n, [n], SEEDS[:2], {k: (k,) for k in ALL})
    for n in ("heavy", "near_saturation"):
        traffic(lines, records, "Sensor tests · "+n, [n], SEEDS[:1],
                {k: (k,) for k in ("saturation", "B-42", "C-42", *SENSORS)})


def branches(lines):
    cases = json.loads((ROOT/"branches.json").read_text())
    fields = ("delay", "throughput", "queue", "worst_wait", "fairness")
    rows = []
    for v in cases:
        change = [v["changed"][k]-v["original"][k] for k in fields]
        rows.append([v["name"], v["seed"], v["time"], v["category"], v["side"], v["elapsed"],
                     "/".join(map(str, v["queues"])), int(v["congested"]),
                     f'{v["action"]}→{v["target"]}', *change])
    table(lines, "## Expert correction minus student over 120 s",
          ["Profile", "Seed", "t", "Type", "Green", "Age", "N/E/S/W Q", "Loaded", "Action",
           "Δ delay", "Δ veh/h", "Δ Q", "Δ worst wait", "Δ fairness"], rows)


def offline(lines):
    scores = json.loads((ROOT/"scores.json").read_text())
    for group, data in scores.items():
        table(lines, "## "+group.title()+" classification (%)",
              ["Arm", "Macro F1", "SW precision", "SW recall", "SW F1", "Destination", "End to end"],
              [[label(k), *[v[m]*100 for m in ("macro_f1", "switch_precision", "switch_recall",
                                               "switch_f1", "destination", "correct_switch")]]
               for k, v in data.items()])
    table(lines, "## Checkpoints", ["Arm", "Parameters", "Bytes", "Best interval", "Intervals",
                                    "Best updates", "Total updates", "Fit s"], [
        [label(k), json.loads((folder/"config.json").read_text())["parameters"],
         (folder/"best.pt").stat().st_size, info["selected"], info["epochs"],
         info["selected"]*457, info["epochs"]*457, info["seconds"]]
        for k in MODELS+REFINED
        for folder in [(ROOT if k in REFINED else ROOT.parent/"imitation444")/k.removeprefix("new-")]
        for info in [json.loads((folder/"summary.json").read_text())]])


def report():
    records, events = checked()
    winner, trace = select(records)
    print(winner, trace)
    lines = ["# Phase 4.4.5 · Measured results", "",
             "[Methods and interpretation](expert_guided_refinement.md). B and C denote AI V3. "
             "3.1 denotes the single aggregation round. Suffixes are learner seeds. "
             "Dashes mark unavailable or undefined values. Intervals use joint demand-seed resampling.", ""]
    offline(lines)
    traffic(lines, records, "Expanded development", PRIMARY, SEEDS,
            {**FAMILIES, **{k: (k,) for k in MODELS+REFINED}})
    lines.append("## Paired evidence")
    statistics(lines, records)
    diagnostics(lines, records, events)
    branches(lines)
    (ROOT/"results.md").write_text("\n".join(lines).rstrip()+"\n", encoding="utf8")
    (ROOT/"decision.json").write_text(json.dumps(dict(winner=winner, trace=trace), indent=2))


if __name__ == "__main__":
    report()
