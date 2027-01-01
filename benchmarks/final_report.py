"""Validate every Phase 5 arm and publish compact aggregate tables only."""
import csv
from hashlib import sha256
import json
from pathlib import Path
from statistics import fmean, stdev

import numpy as np

from benchmarks.final import (ARMS, FLAGS, PROFILES, SEEDS, SIDES, ROOT, ai,
                              panel, path, verify)

PRIMARY = PROFILES[:10]
REFS = ("native", "saturation")
SHORT = ("V1", "V2", "V3", "V4", "V5", "AI")
METRICS = """mean_inclusive_s throughput_vph mean_wait_s median_wait_s p95_wait_s max_wait_s
max_continuous_s peak_queue max_direction_queue pending unfinished pending_vehicle_s
over_120 over_180 over_300 missed worst_direction_s utilization_pct transition_s
fairness_overrides safety_overrides deadlines crossed due departed""".split()
OUT = Path("docs")
EPS = 1e-9


def load():
    data = {}
    for cfg, xml in panel():
        for key in ARMS:
            item = json.loads(path(cfg, key).read_text())
            verify(item, cfg, xml, key)
            idx = cfg["name"], cfg["seed"], key
            for i, limit in enumerate((120, 180, 300), 3):
                if sum(item["bins"][i:]) != item["rows"][0][f"over_{limit}"]:
                    raise ValueError(idx)
            data[idx] = item
    if len(data) != 1560 or len(list(ROOT.glob("*.json"))) != len(data):
        raise ValueError("Missing or unexpected files")
    return data


def score(diff):
    return [int((diff > EPS).sum()), int((abs(diff) <= EPS).sum()), int((diff < -EPS).sum())]


def contrast(ref, student):
    """Arrays are seeds by profile. Keep paired profiles together in every draw."""
    if ref.shape != student.shape or ref.shape != (20, 10):
        raise ValueError("Incomplete pairs")
    draw = np.random.default_rng(5).integers(20, size=(10000, 20))
    d = ref - student
    delta = d.mean(axis=1)[draw].mean(axis=1)
    base = ref.mean(axis=1)[draw].mean(axis=1)

    def interval(point, samples):
        return np.round([point, *np.percentile(samples, [2.5, 97.5])], 4).tolist()

    return dict(seconds=interval(d.mean(), delta), percent=interval(100*d.mean()/ref.mean(), 100*delta/base),
                scenarios=score(d.mean(axis=0)), cases=score(d), paired_sd=round(float(d.mean(axis=1).std(ddof=1)), 4))


def aggregate(items):
    rows = []
    for i in range(5):
        row = []
        for metric in METRICS:
            values = [item["rows"][i].get(metric) for item in items]
            valid = [v for v in values if v is not None]
            row.append(round(fmean(valid), 5) if valid else None)
        rows.append(row)
    calls = [v for item in items for v in item["us"]]
    return dict(rows=rows, bins=[sum(b) for b in zip(*(item["bins"] for item in items))],
                flags=[sum(item["rows"][0][k] for item in items) for k in FLAGS],
                latency=[len(calls), round(fmean(calls), 3), round(float(np.percentile(calls, 95)), 3)]
                if calls else None)


def summarize(data):
    delays = {k: np.array([[data[p, s, k]["rows"][0]["mean_inclusive_s"] for p in PRIMARY]
                           for s in SEEDS]) for k in ARMS}
    comparisons = {k: contrast(delays[k], delays[ai.KEY]) for k in REFS}
    groups = {p: [aggregate([data[n, s, k] for n in (PRIMARY if p == "primary" else (p,))
                             for s in SEEDS]) for k in ARMS] for p in ("primary", *PROFILES)}
    sd = [round(stdev(delays[k].mean(axis=1)), 5) for k in ARMS]
    digest = sha256("".join(item["hash"] for item in data.values()).encode()).hexdigest()
    return dict(arms=ARMS, names=[ai.CONTROLLERS[k].name for k in ARMS], groups=groups,
                metrics=METRICS, flags=FLAGS, sides=SIDES, comparisons=comparisons,
                sd=sd, panel_sha256=digest, seeds=SEEDS, checkpoint=ai.SHA)


def write_tables(result, data):
    groups = result["groups"]
    with (OUT/"final_regressions.csv").open("w", newline="") as out:
        writer = csv.writer(out, lineterminator="\n")
        writer.writerow(["reference", "profile", "seed", "ref_s", "ai_s", "extra_s", "extra_pct"])
        for key in REFS:
            for p in PRIMARY:
                for s in SEEDS:
                    ref, student = (data[p, s, k]["rows"][0]["mean_inclusive_s"] for k in (key, ai.KEY))
                    if student > ref + EPS:
                        writer.writerow([key, p, s, *[f"{v:.6f}" for v in
                                         (ref, student, student-ref, (student-ref)*100/ref)]])
    lines = ["# Phase 5 · measured tables", "", "[Protocol and interpretation](final_evaluation.md) · "
             "[Every primary AI delay regression](final_regressions.csv) · [Full summary](final_summary.json)",
             "", "V1–V5 follow version order. AI denotes independent B-123. Units are seconds unless indicated. "
             "W/T/L counts AI wins, ties and losses on inclusive delay. SD is across seed averages.", ""]

    def table(header, rows):
        lines.append("| " + " | ".join(header) + " |")
        lines.append("|" + "---|"*len(header))
        for row in rows:
            lines.append("| " + " | ".join("—" if v is None else f"{v:.3f}" if isinstance(v, float)
                                           else str(v) for v in row) + " |")
        lines.append("")

    for k, c in result["comparisons"].items():
        lines.append(f"### AI savings against {ai.CONTROLLERS[k].name}\n")
        table(["Unit", "Estimate", "95% low", "95% high"], [[v, *c[v]] for v in ("seconds", "percent")])
        lines.append(f"Scenario W/T/L {c['scenarios']} · case W/T/L {c['cases']} · paired SD {c['paired_sd']} s\n")
    for title, profiles in (("Primary", PRIMARY), ("Diagnostics only", PROFILES[10:])):
        lines.append(f"## {title} · delay per due vehicle\n")
        rows = []
        for p in profiles:
            values = [a["rows"][0][0] for a in groups[p]]
            best = ", ".join(s for s, v in zip(SHORT, values) if v-min(values) <= EPS)
            rows.append([p, *values, best, values[0]-values[-1], values[4]-values[-1]])
        table(["Profile", *SHORT, "Lowest", "V1−AI", "V5−AI"], rows)
    table(["Primary SD", *SHORT], [["Delay", *result["sd"]]])
    for p, arms in groups.items():
        lines.append(f"## {p.replace('_', ' ').title()}\n")
        table(["Metric", *SHORT], [[m, *values] for m, values in zip(METRICS, zip(*(a["rows"][0] for a in arms)))])
        table(["Pooled wait bins", "≤30", "30–60", "60–120", "120–180", "180–300", ">300"],
              [[k, *a["bins"]] for k, a in zip(SHORT, arms)])
        table(["Audit totals", *FLAGS], [[k, *a["flags"]] for k, a in zip(SHORT, arms)])
        calls = arms[-1]["latency"]
        if calls:
            lines.append(f"AI inference · {calls[0]} calls · mean {calls[1]} µs · P95 {calls[2]} µs\n")
        else:
            lines.append("No neural calls. Single legal actions bypass inference.\n")
        for i, side in enumerate(SIDES[1:], 1):
            lines.append(f"<details><summary>{side.title()} · approach means</summary>\n")
            table(["Metric", *SHORT], [[m, *values] for m, values in zip(METRICS, zip(*(a["rows"][i] for a in arms)))
                                       if any(v is not None for v in values)])
            lines.append("</details>\n")
    (OUT/"final_tables.md").write_text("\n".join(lines).rstrip()+"\n", encoding="utf8", newline="\n")


def replay_flag():
    """Reproduce the sole observed clearance flag outside the performance sample."""
    from time import perf_counter
    import traci.constants as tc
    from benchmarks.final import Trace, Runner, profile

    start = perf_counter()
    cfg, routes = profile("heavy", 513709, 900)
    saved = json.loads(path(cfg, "native").read_text())
    with Runner(scenario=cfg, routes=routes, analytics=True) as runner:
        trace = Trace(runner)
        while runner.time < 900:
            prior = trace.uncleared
            previous = trace.previous_clear
            runner.step()
            trace.sample(runner)
            if trace.uncleared > prior:
                print("New green sample", runner.time, "prior clearance", previous, occupied)
            if runner.observation.signal.stage == "all_red":
                occupied = [(v, row[tc.VAR_LANE_ID], row[tc.VAR_LANEPOSITION], row[tc.VAR_LENGTH])
                            for v, row in runner.analytics.rows.items()
                            if row[tc.VAR_LANE_ID].startswith(":") or ("_out_" in row[tc.VAR_LANE_ID]
                            and row[tc.VAR_LANEPOSITION] < row[tc.VAR_LENGTH])]
        for row in saved["rows"]:
            for k, value in trace.row(runner, row["side"]).items():
                if not k.endswith("_us") and value != row[k]:
                    raise ValueError((row["side"], k))
    print("Reproduced", perf_counter()-start)


if __name__ == "__main__":
    measured = load()
    summary = summarize(measured)
    text = json.dumps(summary, separators=(",", ":"), allow_nan=False)
    (OUT/"final_summary.json").write_text(text+"\n", newline="\n")
    write_tables(summary, measured)
    print(len(measured), summary["panel_sha256"], summary["comparisons"])
    print("Audit", {k: sum(d["rows"][0][k] for d in measured.values()) for k in FLAGS})
