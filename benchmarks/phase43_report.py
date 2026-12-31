"""Rebuild Phase 4.3 learning curves and matched comparisons from local CSVs."""
import argparse
from collections import defaultdict
import csv
from html import escape
from math import isfinite
from pathlib import Path
from statistics import fmean

from junctioniq.common.catalog import display
from .phase43 import BASE, PANEL, PRIMARY, PROFILES, STUDY, export

METRICS = {
    "mean_inclusive_s": "Delay (s)", "mean_wait_s": "Wait (s)", "p95_wait_s": "P95 (s)",
    "max_wait_s": "Max wait (s)", "crossed": "Crossings", "pending": "Pending",
    "pending_vehicle_s": "Pending (veh s)", "mean_queue": "Mean queue", "peak_queue": "Peak queue",
    "missed": "Missed", "over_300": "Over 300 s", "transition_s": "Transition (s)",
    "fair_hour": "Fairness/h", "deadlines": "Deadlines", "worst_direction_s": "Worst delay (s)",
}
ARMS = (*BASE, "best", "final")
COLORS = ("#0369a1", "#d97706", "#047857", "#a21caf", "#c02639", "#475569")


def read(root, name):
    with (root / (name+".csv")).open(newline="", encoding="utf8") as stream:
        return list(csv.DictReader(stream))


def mean(rows, key):
    values = [float(r[key]) for r in rows if r[key] != ""]
    if not all(map(isfinite, values)) or (values and len(values) != len(rows)):
        raise ValueError(f"Incomplete metric {key}")
    return fmean(values) if values else None


def differences(value, reference):
    if value is None or reference is None:
        return None, None
    delta = value-reference
    return delta, 100*delta/reference if reference else None


def compare(rows):
    groups = defaultdict(dict)
    for row in rows:
        if row["side"] != "total":
            continue
        case = groups[row["scenario"], int(row["seed"])]
        if row["controller"] in case:
            raise ValueError("Duplicate arm")
        case[row["controller"]] = row
    seeds = (20000, 20001, 20002)
    if set(groups) != {(s, i) for s in PROFILES for i in seeds}:
        raise ValueError("Incomplete validation cases")
    for case in groups.values():
        hashes = {r["demand_sha256"] for r in case.values()}
        if set(case) != set(ARMS) or len(hashes) != 1 or not all(hashes):
            raise ValueError("Unmatched experiment")
    summary, deltas = [], []
    for scenario in PROFILES:
        averages = {}
        for label in ARMS:
            trials = [groups[scenario, i][label] for i in seeds]
            metrics = {key: mean(trials, key) for key in METRICS}
            averages[label] = metrics
            summary.append(dict(scenario=scenario, controller=label, **metrics))
        strongest = min(BASE, key=lambda a: averages[a]["mean_inclusive_s"])
        for label in ("best", "final"):
            for comparison, ref in (("fixed", "native"), ("saturation", "saturation"),
                                    ("strongest", strongest)):
                for metric in METRICS:
                    value = averages[label][metric]
                    baseline = averages[ref][metric]
                    delta, percent = differences(value, baseline)
                    deltas.append(dict(scenario=scenario, controller=label, comparison=comparison,
                                       reference=ref, metric=metric, value=value, baseline=baseline,
                                       difference=delta, percent=percent))
    return summary, deltas


def tables(summary, deltas):
    """A compact, versionable report of aggregate results, separate from raw traces."""
    def number(v, sign=False):
        if v is None:
            return "—"
        if abs(v) < .005 and v != 0:
            return f"{v:+.2g}" if sign else f"{v:.2g}"
        return f"{v:+.2f}" if sign else f"{v:.2f}"

    def change(row):
        delta = number(row["difference"], True)
        pct = number(row["percent"], True)
        return f"{delta} ({pct}%)" if row["percent"] is not None else delta

    lines = [
        "# Phase 4.3 results by profile",
        "",
        "See the [study design and interpretation](dqn_phase43.md). Each cell averages three "
        "900 s runs on validation seeds 20000, 20001 and 20002. Maxima, P95 and worst-direction "
        "delay are computed within each run first. Fractional counts reflect averaging.",
        "",
        "Delay includes pending demand. Wait is cumulative stopped time. Missed counts vehicle-green "
        "opportunities. Deadlines count observed service breaches, including those under the native "
        "schedule. Native has no supervisor. Relative differences use the reference mean as denominator. "
        "Dashes indicate unavailable values. Zero denominators have only absolute changes.",
        "",
        "Differences are DQN minus reference. Lower is better for delay. Higher is better for crossings. "
        "The strongest reference minimizes mean delay per scenario across the five conventional arms. "
        "Ties use the displayed order. The last three profiles are distribution shifts.",
    ]
    for name in PROFILES:
        rows = [r for r in summary if r["scenario"] == name]
        changes = [r for r in deltas if r["scenario"] == name]
        strongest = next(r["reference"] for r in changes if r["comparison"] == "strongest")
        lines.extend(["", "## "+name.replace("_", " ").capitalize(), "",
                      "| Metric | "+" | ".join(map(display, ARMS))+" |",
                      "| --- |"+" ---: |"*7])
        for key, label in METRICS.items():
            lines.append("| "+label+" | "+" | ".join(number(r[key]) for r in rows)+" |")
        lines.extend(["", "<details>", f"<summary>Absolute and relative changes · strongest arm is {display(strongest)}</summary>",
                      "", "| Metric | "+" | ".join(f"{display(a)} vs {display(b)}" for a in ("best", "final")
                          for b in ("native", "saturation", "strongest"))+" |", "| --- |"+" ---: |"*6])
        for key, label in METRICS.items():
            cells = [change(r) for r in changes if r["metric"] == key]
            lines.append("| "+label+" | "+" | ".join(cells)+" |")
        lines.extend(["", "</details>"])
    return "\n".join(lines)+"\n"


def panel(rows):
    by_step = defaultdict(list)
    for r in rows:
        by_step[int(r["step"])].append(r)
    result = []
    for step, group in sorted(by_step.items()):
        if len(group) != len(PANEL) or {r["scenario"] for r in group} != set(PANEL):
            raise ValueError("Incomplete monitoring panel")
        metrics = "mean_inclusive_s fair_hour avg_green_s transition_s crossed max_wait_s p95_wait_s"
        result.append(dict(step=step, **{k: mean(group, k) for k in metrics.split()},
                           supervised=100*mean(group, "supervised")/mean(group, "completed_greens"),
                           hold=100*mean(group, "free_holds")/mean(group, "choices")))
    return result


def plot(path, title, charts, limit, axis="valid transitions"):
    height = 72+260*((len(charts)+1)//2)
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="1300" height="{height}" '
             f'viewBox="0 0 1300 {height}"><rect width="100%" height="100%" fill="#f1f5f9"/>',
             '<style>text{font:14px sans-serif;fill:#334155}.title{font:bold 18px sans-serif}</style>',
             f'<text class="title" x="22" y="36">{escape(title)} · x = {escape(axis)}</text>']
    for i, (name, rows, keys) in enumerate(charts):
        steps = [float(r["step"]) for r in rows]
        values = [[float(r[key]) for r in rows] for key in keys]
        low, high = min(map(min, values)), max(map(max, values))
        if low == high:
            low, high = low-1, high+1
        parts.append(f'<g transform="translate({650*(i%2)+12},{260*(i//2)+58})">'
                     '<rect width="626" height="246" rx="10" fill="white"/>'
                     f'<text x="18" y="26" class="title">{escape(name)}</text>')
        for j in range(5):
            y = 66+35*j
            parts.append(f'<path d="M80 {y}h520" stroke="#e2e8f0"/>'
                         f'<text x="74" text-anchor="end" y="{y+4}">{high-(high-low)*j/4:.4g}</text>'
                         f'<text x="{80+130*j}" text-anchor="middle" y="228">{limit*j/4:g}</text>')
        for j, (label, series) in enumerate(zip(keys.values(), values)):
            color, x = COLORS[j], 20+(230 if len(keys) == 2 else 98)*j
            coords = " ".join(f"{80+520*t/limit:.2f},{66+140*(high-v)/(high-low):.2f}"
                              for t, v in zip(steps, series))
            parts.append(f'<path d="M{x} 46h14" stroke="{color}" stroke-width="3"/>'
                         f'<text x="{x+18}" y="51">{escape(label)}</text>'
                         f'<polyline fill="none" stroke="{color}" stroke-width="1.5" points="{coords}"/>')
        parts.append("</g>")
    path.write_text("\n".join(parts+["</svg>"]), encoding="utf8")


def curves(root):
    updates, episodes, progress, actions, validation = (
        read(root, key) for key in ("updates", "episodes", "progress", "actions", "validation"))
    history = panel(validation)
    export(root/"panel.csv", history)
    limit = int(progress[-1]["step"])
    loss = [float(r["loss"]) for r in updates]
    for i, r in enumerate(updates):
        r["smoothed"] = fmean(loss[max(0, i-99):i+1])
    distribution = []
    labels = ["HOLD", "North", "East", "South", "West"]
    for start in range(0, len(actions), 500):
        block = actions[start:start+500]
        shares = {name: 100*fmean(int(r["requested"]) == i for r in block)
                  for i, name in enumerate(labels)}
        distribution.append(dict(step=block[-1]["step"], forced=100*mean(block, "forced"), **shares))
    plot(root/"learning.svg", "Exploratory training · completed episodes", [
        ("Huber loss", updates, {"loss": "Raw", "smoothed": "Last 100"}),
        ("Q-values per batch", updates, {"q": "Predicted", "target": "Target"}),
        ("Gradient norm before clipping", updates, {"grad": "Norm"}),
        ("Exploration probability", progress, {"epsilon": "Epsilon"}),
        ("Episode return", episodes, {"reward": "Reward"}),
        ("Demand-normalized delay (s)", episodes, {"mean_inclusive_s": "Delay"}),
        ("Replay occupancy (transitions)", progress, {"replay": "Occupied"}),
        ("Requests and forced share per 500 steps (%)", distribution,
         {**{k: k for k in labels}, "forced": "Forced"}),
    ], limit)
    plot(root/"validation.svg", "Greedy monitoring · five profiles · seed 20000", [
        (label, history, {key: "Panel"}) for key, label in {
            "mean_inclusive_s": "Demand-normalized delay (s)", "crossed": "Crossings per 900 s",
            "fair_hour": "Fairness overrides per hour", "supervised": "Mandatory green endings (%)",
            "avg_green_s": "Mean completed green (s)", "transition_s": "Transition time (s)",
            "max_wait_s": "Maximum cumulative wait (s)", "p95_wait_s": "P95 wait (s)",
            "hold": "HOLD among multiple-action decisions (%)",
        }.items()
    ], limit)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=PRIMARY)
    parser.add_argument("--curves-only", action="store_true")
    args = parser.parse_args()
    curves(args.root)
    if not args.curves_only:
        summary, deltas = compare(read(STUDY, "final"))
        export(STUDY/"means.csv", summary)
        export(STUDY/"differences.csv", deltas)
        (STUDY/"results.md").write_text(tables(summary, deltas), encoding="utf8")


if __name__ == "__main__":
    main()
