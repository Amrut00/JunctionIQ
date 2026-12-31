"""Phase 4.4.4 matched traffic, classification and distribution-shift evidence."""
from collections import Counter
import csv
from hashlib import sha256
import json
from statistics import fmean
from time import perf_counter_ns

import numpy as np
import torch

from benchmarks.expert_audit import nearest
from benchmarks import phase43, phase442
from benchmarks.imitation import (archive, checkpoint, dev_inputs, path_for, phase441,
                                  validate_case)
from benchmarks.phase441_report import aggregate
from junctioniq.common.catalog import display
from junctioniq.environment.features import LOW
from training.imitation import ROOT, RUNS, dataset
from training.student import StudentPolicy

REFERENCES = ("native", "actuated", "adaptive", "saturation", "legal_hold", "best",
              "double_best", "exact_best")
COLUMNS = {
    "Delay s,Wait s,P95 s,Max s,Crossed,veh/h,Pending,Pending veh-s":
        "mean_inclusive_s mean_wait_s p95_wait_s max_wait_s crossed throughput_vph pending pending_vehicle_s",
    "Peak Q,Mean Q,Misses,Over 300,Transition s,Worst side s,Deadlines":
        "peak_queue mean_queue missed over_300 transition_s worst_direction_s deadlines",
    "HOLD %,Voluntary %,Supervised %,Fair/h,Safety,Forward µs":
        "hold_pct voluntary_pct supervised_pct fair_hour safety_overrides policy_us",
}
FIELDS = " ".join(COLUMNS.values()).split()
ARMS = (*REFERENCES, *RUNS, "A", "B", "C")


def label(arm):
    if arm == "C":
        return "AI V3 — Expert Guided (C)"
    return f"AI V3-{arm}" if arm in (*RUNS, "A", "B", "C") else display(arm)


def fmt(v):
    if v is None:
        return "—"
    return f"{v:.2f}" if isinstance(v, float) else str(v)


def table(lines, heading, rows):
    lines.extend(["", "| "+" | ".join(heading)+" |", "|"+" --- |"*len(heading)])
    for row in rows:
        if len(row) != len(heading):
            raise ValueError(row)
        lines.append("| "+" | ".join(map(fmt, row))+" |")
    lines.append("")


def classification(lines):
    results = json.loads((ROOT/"classification.json").read_text())
    for group, scores in results.items():
        lines.append(f"## {group.title()} classification")
        for titles, keys in [
            ("Accuracy,Balanced,Macro P,Macro R,Macro F1,HOLD P,HOLD R",
             "accuracy balanced precision recall macro_f1 hold_precision hold_recall"),
            ("SW P,SW R,SW F1,Destination,End to end",
             "switch_precision switch_recall switch_f1 destination correct_switch")]:
            table(lines, ["Model", *titles.split(",")], [
                [label(k), *[100*v[m] for m in keys.split()]] for k, v in scores.items()])
        table(lines, ["Model", "HOLD n", "SWITCH n", "HOLD %", "Invalid", "N", "E", "S", "W"], [
            [label(k), v["predicted"][0], sum(v["predicted"][1:]), 100*v["predicted"][0]/v["count"],
             v["invalid"], *v["predicted"][1:]] for k, v in scores.items()])
        lines.append("Destination accuracy by true direction, then end-to-end recall including missed switches.")
        table(lines, ["Model", "N", "E", "S", "W", "End N", "End E", "End S", "End W"], [
            [label(k), *[100*z for z in v["direction"]+v["end_direction"]]] for k, v in scores.items()])
        lines.append("Confusion counts. Each true-action column contains predicted H/N/E/S/W counts in order.")
        table(lines, ["Model", "True H", "True N", "True E", "True S", "True W"], [
            [label(k), *[" / ".join(map(str, row)) for row in v["matrix"]]] for k, v in scores.items()])
        lines.append("Per-profile accuracy / macro-F1 / SWITCH F1 (%).")
        table(lines, ["Profile", *map(label, scores)], [
            [name, *[" / ".join(f'{100*v["scenarios"][name][m]:.1f}' for m in
                                ("accuracy", "macro_f1", "switch_f1")) for v in scores.values()]]
            for name in scores["hold"]["scenarios"]])


def checked(cfg, xml, run):
    name, seed = cfg["name"], cfg["seed"]
    path = path_for(name, seed, run)
    item = json.loads(path.read_text())
    validate_case(item["rows"], name, seed, run, sha256(xml).hexdigest())
    if item["model"] != checkpoint(run)[1]:
        raise ValueError("Checkpoint changed")
    if len(item["reviews"]) != item["modes"].get("review", 0):
        raise ValueError("Incomplete review trace")
    return item


def summarize(rows):
    result = aggregate(rows, measures=FIELDS)
    # Historical timing either measures scripted callbacks or the external placeholder.
    if rows[0]["controller"] in REFERENCES:
        result["policy_us"] = None
    return result


def matched(lines, title, rows, arms):
    lines.append("## "+title)
    summaries = {}
    for arm in arms:
        group = [r for r in rows if r["controller"] == arm or
                 (arm in ("A", "B", "C") and r["controller"].startswith(arm+"-"))]
        summaries[arm] = summarize(group)
    for headings, fields in COLUMNS.items():
        table(lines, ["Controller", *headings.split(",")], [
            [label(k), *[s[f] for f in fields.split()]] for k, s in summaries.items()])
    return summaries


def delta(value, ref):
    if ref is None or value is None:
        return "—"
    diff = value-ref
    return f"{diff:+.2f} / {100*diff/ref:+.2f}%" if ref else f"{diff:+.2f} / n.a."


def differences(lines, summaries):
    for ref in ("saturation", "native"):
        lines.append("### Primary differences from "+label(ref))
        table(lines, ["Metric", *map(label, RUNS)], [
            [field, *[delta(summaries[k][field], summaries[ref][field]) for k in RUNS]]
            for field in FIELDS if field != "policy_us" and summaries[ref][field] is not None])


def paired(lines, rows):
    index = {(r["scenario"], r["seed"], r["controller"]): r for r in rows}
    lines.append("## Individual delay differences from V5 / V1 (s)")
    details, cases = [], []
    regressions = Counter()
    for cfg, _ in phase441.inputs():
        scenario, seed = cfg["name"], cfg["seed"]
        changes = []
        for run in RUNS:
            row = index[scenario, seed, run]
            delays = []
            for ref in ("saturation", "native"):
                baseline = index[scenario, seed, ref]
                delays.append(row["mean_inclusive_s"]-baseline["mean_inclusive_s"])
                current, target = summarize([row]), summarize([baseline])
                for field in FIELDS:
                    if field == "policy_us":
                        continue
                    a, b = current[field], target[field]
                    if a is not None and b is not None:
                        details.append([scenario, seed, run, ref, field, a, b, a-b, 100*(a-b)/b if b else None])
                        if scenario in phase441.PROFILES[:10]:
                            worse = a < b if field in ("crossed", "throughput_vph", "voluntary_pct") else a > b
                            regressions[ref, field, run] += int(worse)
            changes.append(" / ".join(f"{d:+.2f}" for d in delays))
        cases.append([scenario, seed, *changes])
    table(lines, ["Profile", "Seed", *map(label, RUNS)], cases)
    lines.append("## Primary cases with worse values out of 30")
    for ref in ("saturation", "native"):
        lines.append("Relative to "+label(ref)+". Ties excluded. Higher crossings, throughput and "
                     "voluntary share are favorable. Other listed measures use lower values.")
        table(lines, ["Metric", *map(label, RUNS)], [
            [field, *[regressions[ref, field, run] for run in RUNS]]
            for field in FIELDS if field != "hold_pct" and (ref, field, RUNS[0]) in regressions])
    with (ROOT/"paired.csv").open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow("scenario seed run reference metric value baseline difference percent".split())
        writer.writerows(details)


def shift_distance(x, mask, reference):
    # Shared A-space for all students. Same mask and same current green.
    vectors = np.concatenate((reference[0], x[:, :95]))
    masks = np.concatenate((reference[1], mask))
    keys = vectors[:, 84:88].argmax(1)*32 + masks @ (2**np.arange(5))
    vectors[:, LOW < 0] = (vectors[:, LOW < 0]+1)/2
    train = np.arange(len(vectors)) < len(reference[0])
    _, dist = nearest(vectors, keys, train, ~train)
    return dist[~train]


def shift(lines, items):
    lines.append("## Exposure and independent shadow diagnostics")
    base, mask, _ = dataset("train")
    reference = base[:, :95].numpy(), mask.numpy()
    audit, audit_mask, _ = dataset("audit")

    def exposure(name, x, legal):
        d = shift_distance(x, legal, reference)
        return [name, len(x), int(np.isinf(d).sum()), f"{np.median(d):.4f}",
                f"{np.percentile(d,90):.4f}", 100*np.mean(d > .1), 100*np.mean(x[:, -2])]

    exposures = [exposure("Expert audit", audit.numpy(), audit_mask.numpy())]
    shadow, modes, timing = [], [], []
    for run in RUNS:
        counts, x, masks, latencies = Counter(), [], [], []
        for item in items[run]:
            row = item["rows"][0]
            path = path_for(row["scenario"], row["seed"], run)
            counts.update(item["modes"])
            latencies.extend(item["latency"])
            if item["reviews"]:
                with np.load(path.with_suffix(".npz"), allow_pickle=False) as archive:
                    x.append(archive["x"])
                    masks.append(archive["mask"])
                if len(x[-1]) != len(item["reviews"]):
                    raise ValueError("Diagnostic alignment")
            streak, last = 0, None
            for v in item["reviews"]:
                a = v["action"]
                counts["hold"] += int(a == 0)
                if "shadow" not in v:
                    continue
                if not v["legal"]:
                    counts["masked"] += 1
                    streak = 0
                    continue
                target = v["shadow"]
                part = int(v["time"]//300)
                counts[part] += 1
                counts["errors", part] += int(a != target)
                counts["missed"] += int(not a and target != 0)
                counts["extra"] += int(a != 0 and not target)
                counts["wrong"] += int(a != 0 and target != 0 and a != target)
                same_green = (v["side"], v["time"]-v["elapsed"])
                streak = (streak+1 if last == same_green else 1) if not a and target else 0
                counts["repeat"] += int(streak >= 2)
                last = same_green
        exposures.append(exposure(label(run), np.concatenate(x), np.concatenate(masks)))
        modes.append([label(run), *[counts[k] for k in ("single", "mandatory", "scheduled", "review", "hold")],
                      100*counts["hold"]/counts["review"]])
        n = sum(counts[i] for i in range(3))
        shadow.append([label(run), n, counts["masked"], *[counts[k] for k in
                       ("missed", "repeat", "extra", "wrong")],
                       100*sum(counts["errors", i] for i in range(3))/n,
                       *[100*counts["errors", i]/counts[i] for i in range(3)]])
        timing.append([label(run), len(latencies), fmean(latencies), *np.percentile(latencies, [50, 95])])
    table(lines, ["Model", "Single", "Mandatory choice", "Scheduled", "Reviews", "Review holds", "Hold %"], modes)
    table(lines, ["Model", "Reviews", "Unmatched", "Median", "P90", "Above .10 %", "Congested %"], exposures)
    table(lines, ["Model", "Legal", "Masked", "Missed", "Repeat", "Extra", "Wrong side",
                  "Error %", "0–300", "300–600", "600–900"], shadow)
    table(lines, ["Model", "Forwards", "Mean µs", "Median µs", "P95 µs"], timing)


def latency(lines, historical):
    torch.set_num_threads(1)
    x, masks, _ = dataset("development")
    samples = np.linspace(0, len(x)-1, 544, dtype=int)
    rows = []
    for arm in ("actuated", "adaptive", "saturation"):
        timings = [r["policy_us"] for r in historical if r["controller"] == arm
                   and r["scenario"] in phase441.PROFILES[:10]]
        rows.append([label(arm), "Archived callback means", fmean(timings), *np.percentile(timings, [50, 95])])
    for arm in ("legal_hold", "best", "double_best", "exact_best", *RUNS):
        if arm in RUNS:
            student = StudentPolicy(checkpoint(arm)[0])
        elif arm != "legal_hold":
            agent = phase43.policy({**phase441.MODELS, **phase442.MODELS}[arm])
        timings = []
        for i in samples:
            state, mask = x[i].numpy(), masks[i].numpy()
            if arm in RUNS:
                student.vector, student.review = state, True
            start = perf_counter_ns()
            if arm in RUNS:
                action, _ = student.propose(mask)
            elif arm == "legal_hold":
                action = phase441.legal_hold(mask)
            else:
                action = agent.select([state[:95]], [mask])[0]
            timings.append((perf_counter_ns()-start)/1000)
            if not mask[action]:
                raise ValueError("Invalid timed proposal")
        times = timings[32:]
        rows.append([label(arm), "Development decisions", fmean(times), *np.percentile(times, [50, 95])])
    lines.append("## Separate CPU timing check")
    table(lines, ["Model", "Source", "Mean µs", "Median µs", "P95 µs"], rows)


def report():
    lines = ["# Phase 4.4.4 · Measured results", "",
             "See [protocol and definitions](expert_guided_ai.md). Classification scores are percentages. "
             "Positive differences mean higher values. Undefined comparisons use a dash or n.a.", ""]
    classification(lines)
    development = [checked(cfg, xml, run)["rows"][0] for cfg, xml, _ in dev_inputs() for run in RUNS]
    dev = matched(lines, "Closed-loop development", development, ARMS[len(REFERENCES):])
    if min("ABC", key=lambda k: dev[k]["mean_inclusive_s"]) != "C":
        raise ValueError("Revisit development selection")
    (ROOT/"selection.json").write_text(json.dumps(dict(name="AI V3 — Expert Guided",
        variant="C", live=False, checkpoints={k: checkpoint(k)[1] for k in ("C-42", "C-123")})))
    historical = [r for r in archive() if r["controller"] in REFERENCES]
    cases = list(phase441.inputs())
    items = {run: [checked(cfg, xml, run) for cfg, xml in cases] for run in RUNS}
    rows = historical+[item["rows"][0] for group in items.values() for item in group]
    primary = [r for r in rows if r["scenario"] in phase441.PROFILES[:10]]
    summaries = matched(lines, "Primary validation", primary, ARMS)
    differences(lines, summaries)
    lines.append("## Mean inclusive delay by profile (s)")
    table(lines, ["Profile", *map(label, ARMS)], [[name, *[
        fmean(r["mean_inclusive_s"] for r in rows if r["scenario"] == name and
              (r["controller"] == k or r["controller"].startswith(k+"-"))) for k in ARMS]]
        for name in phase441.PROFILES])
    for name in phase441.PROFILES[10:]:
        matched(lines, name, [r for r in rows if r["scenario"] == name], ARMS)
    paired(lines, rows)
    shift(lines, {k: v[:30] for k, v in items.items()})
    latency(lines, historical)
    (ROOT/"results.md").write_text("\n".join(lines).rstrip()+"\n", encoding="utf8")
    (ROOT/"primary.json").write_text(json.dumps(summaries, allow_nan=False))


if __name__ == "__main__":
    report()
