"""Verify matches and generate traffic, behavior and distribution tables."""
from collections import defaultdict
from hashlib import sha256
import json
from statistics import fmean

import numpy as np

from junctioniq.common.catalog import BEST, DELAY_S, badges, display, winner
from junctioniq.common.observations import DIRECTIONS
from training.config import SCENARIOS
from .phase43 import BASE, STUDY, PROFILES, export
from .phase43_report import METRICS, read, differences
from .phase441 import ROOT, ARMS, SEEDS, MODELS, inputs, case_path

REFERENCES = ("legal_hold", "best", "saturation")
MEASURES = {**METRICS, "avg_green_s": "Green (s)", "maximum_endings": "At maximum",
            "maximum_overrides": "Max overrides", "worst_wait_s": "Worst mean wait (s)"}
RATES = {"hold_pct": ("free_holds", "choices"), "optional_hold_pct": ("eligible_holds", "eligible"),
         "voluntary_pct": ("voluntary", "completed_greens"),
         "supervised_pct": ("supervised", "completed_greens"),
         "forced_pct": ("forced", "opportunities"), "agreement_pct": ("agreed", "decisions")}
LABELS = ("HOLD %", "Optional HOLD %", "Voluntary %", "Supervised %", "Forced %", "Agreement %")


def validate_case(rows, name, seed, arm, digest, models=MODELS):
    if len(rows) != 5 or [r["side"] for r in rows] != ["total", *DIRECTIONS]:
        raise ValueError("Missing or duplicate approach")
    for r in rows:
        if (r["scenario"], r["seed"], r["controller"], r["demand_sha256"]) != (name, seed, arm, digest):
            raise ValueError("Unmatched case")
    t = rows[0]
    if any(t[k] for k in ("unaccounted", "collisions", "teleports", "uncleared")):
        raise ValueError("Unsafe or inconsistent run")
    if t["green_s"] + t["transition_s"] != 900:
        raise ValueError("Wrong duration")
    if arm in models or arm == "legal_hold":
        if t["decisions"] != t["opportunities"] or not 0 <= t["agreed"] <= t["decisions"]:
            raise ValueError("Invalid decision count")


def verify_archived(rows, archived):
    for r in rows:
        old = archived[r["scenario"], r["seed"], r["controller"], r["side"]]
        for k, v in old.items():
            if k in ("policy_us", "engine_us", "controller_name", "controller_badges"):
                continue
            if v != ("" if r.get(k) is None else str(r[k])):
                raise ValueError((r["scenario"], r["seed"], r["controller"], k, v, r.get(k)))


def load_cases(*, models=MODELS, arms=ARMS, locate=case_path):
    archived = {(r["scenario"], int(r["seed"]), r["controller"], r["side"]): r
                for r in read(STUDY, "final")}
    hashes = {k: sha256(p.read_bytes()).hexdigest() for k, p in models.items()}
    results, decisions = [], []
    for cfg, xml in inputs():
        name, seed = cfg["name"], cfg["seed"]
        case = {arm: json.loads(locate(name, seed, arm).read_text(encoding="utf8")) for arm in arms}
        for arm, data in case.items():
            rows = data["rows"]
            validate_case(rows, name, seed, arm, sha256(xml).hexdigest(), models)
            if data["model"] != hashes.get(arm):
                raise ValueError("Stale checkpoint")
            if arm in (*BASE, "best", "final"):
                verify_archived(rows, archived)
            t = rows[0]
            t["worst_wait_s"] = max(r["mean_wait_s"] for r in rows[1:] if r["mean_wait_s"] is not None)
            if arm in models or arm == "legal_hold":
                t["same_signals"] = int(data["signals"] == case["legal_hold"]["signals"])
                if len(data["choices"]) != t["eligible"]:
                    raise ValueError("Incomplete decision trace")
            if arm in models:
                decisions.extend(dict(scenario=name, seed=seed, controller=arm, **r)
                                 for r in data["choices"])
            results.extend(rows)
    return results, decisions


def aggregate(rows: list[dict], measures=MEASURES) -> dict:
    result = {}
    for k in measures:
        values = [r[k] for r in rows if r.get(k) is not None]
        result[k] = fmean(values) if values else None
    for key, (a, b) in RATES.items():
        count = sum(r.get(b) or 0 for r in rows)
        result[key] = 100*sum(r[a] for r in rows)/count if count and rows[0].get(a) is not None else None
    for k in ("voluntary", "supervised", "completed_greens", "same_signals", "agreed", "decisions"):
        result[k] = sum(r[k] for r in rows) if rows[0].get(k) is not None else None
    return result


def summarize(results, references=REFERENCES, measures=MEASURES):
    totals = [r for r in results if r["side"] == "total"]
    groups = defaultdict(list)
    for r in totals:
        profile, seed, arm = r["scenario"], r["seed"], r["controller"]
        groups[profile, seed, arm].append(r)
        groups[profile, "all", arm].append(r)
        category = "primary" if profile in SCENARIOS else "shift"
        groups[category, "all", arm].append(r)
        groups[category, seed, arm].append(r)
    summary = {key: dict(scenario=key[0], seed=key[1], controller=key[2], **aggregate(rows, measures))
               for key, rows in groups.items()}
    deltas = []
    for (name, seed, arm), r in summary.items():
        for ref in references:
            if arm == ref:
                continue
            for k in (*measures, *RATES):
                value, baseline = r[k], summary[name, seed, ref][k]
                delta, pct = differences(value, baseline)
                deltas.append(dict(scenario=name, seed=seed, controller=arm, reference=ref,
                                   metric=k, value=value, baseline=baseline, difference=delta, pct=pct))
    return summary, deltas


def distribution(values) -> dict:
    if not len(values) or not np.isfinite(values).all():
        raise ValueError("Expected finite observations")
    return dict(n=len(values), mean=float(np.mean(values, dtype=np.float64)),
                **dict(zip(("p05", "p25", "p50", "p75", "p95", "p99"),
                           np.percentile(values, [5, 25, 50, 75, 95, 99]))))


def advantages(decisions):
    groups = defaultdict(list)
    for r in decisions:
        for name in (r["scenario"], "primary" if r["scenario"] in SCENARIOS else "shift"):
            for urgency in ("all", "urgent" if r["service_slack_s"] <= 5 else "relaxed"):
                groups[r["controller"], name, urgency].append(r)
    for (arm, name, urgency), rows in groups.items():
        yield dict(controller=arm, scenario=name, urgency=urgency,
                   **distribution([r["advantage"] for r in rows]),
                   hold_pct=100*fmean(not r["action"] for r in rows),
                   **{k: fmean(r[k] for r in rows) for k in ("q_hold", "q_best", "q_mean")})


def number(x):
    return "—" if x is None else f"{x:.2f}"


def table(summary, name, seed="all", arms=ARMS, measures=MEASURES):
    rows = [summary[name, seed, arm] for arm in arms]
    lines = ["| Metric | "+" | ".join(map(display, arms))+" |", "| --- |"+" ---: |"*len(arms)]
    for k, label in {**measures, **dict(zip(RATES, LABELS))}.items():
        lines.append("| "+label+" | "+" | ".join(number(r[k]) for r in rows)+" |")
    return lines


def direction_table(results, arms=ARMS):
    lines = ["## Primary outcomes by approach", "",
             "Each cell shows delay per due vehicle (s), mean cumulative wait per inserted vehicle (s) "
             "and crossings. The three values average the 30 primary runs.", "",
             "| Policy | North | East | South | West |", "| --- | ---: | ---: | ---: | ---: |"]
    for arm in arms:
        cells = []
        for side in DIRECTIONS:
            subset = [r for r in results if r["scenario"] in SCENARIOS and r["side"] == side
                      and r["controller"] == arm]
            cells.append(" / ".join(number(fmean(r[k] for r in subset if r[k] is not None))
                                    for k in ("mean_inclusive_s", "mean_wait_s", "crossed")))
        lines.append("| "+display(arm)+" | "+" | ".join(cells)+" |")
    return lines


def branch_tables():
    lines = ["## Matched continuations", "",
             "Each change is greedy HOLD minus the alternative request for the best legal switch. "
             "Negative delay favors HOLD. Positive return favors HOLD. The supervisor accepts both actions. "
             "Worst wait is the endpoint maximum of four cumulative approach means. Delay is in vehicle-seconds. "
             "The return columns cover the remaining episode.", ""]
    for arm in ("best", "double_best"):
        rows = read(ROOT, "branches_"+arm)
        assert len(rows) == 32
        lines += ["### "+display(arm), "",
                  "| Profile | At (s) | Slack (s) | Deadline (s) | Predicted gap | Interval return gap | Exact return gap |",
                  "| --- | ---: | ---: | ---: | ---: | ---: | ---: |"]
        metrics = []
        for i in range(0, len(rows), 8):
            holds, switches = rows[i:i+4], rows[i+4:i+8]
            h, s = holds[0], switches[0]
            gaps = [float(h[k])-float(s[k]) for k in ("interval_return", "exact_return")]
            lines.append(f"| {h['scenario']} | {h['at_s']} | {h['slack_s']} | {h['deadline_s']} | "
                         f"{float(h['predicted_gap']):.3f} | {gaps[0]:+.3f} | {gaps[1]:+.3f} |")
            for a, b in zip(holds, switches):
                assert a["action"] == "0" and b["action"] != "0"
                assert all(a[k] == b[k] for k in ("scenario", "at_s", "window_s", "demand_sha256"))
                changes = [float(a[k])-float(b[k]) for k in
                           ("delay_vehicle_s", "crossed", "worst_mean_wait_s", "pending", "overrides")]
                metrics.append(f"| {a['scenario']} | {a['window_s']} | "
                               +" | ".join(f"{v:+.2f}" for v in changes)+" |")
        lines += ["", "| Profile | Window (s) | Delay | Crossings | Worst wait (s) | Pending | Overrides |",
                  "| --- | ---: | ---: | ---: | ---: | ---: | ---: |", *metrics, ""]
    return lines


def comparison_lines(summary, qrows, results, arms, protocol, measures):
    lines = ["# Matched validation by profile and seed", "",
             f"See the [protocol and interpretation]({protocol}). Each profile averages "
             "three seeds. Each seed averages ten primary profiles. Rates pool events. Dashes mean "
             "unavailable or undefined. Optional HOLD requires both HOLD and a legal switch.", ""]
    for name in ("primary", *SCENARIOS, "shift", *[p for p in PROFILES if p not in SCENARIOS]):
        lines.extend(["## "+name.replace("_", " ").capitalize(), "", *table(summary, name, "all", arms, measures), ""])
    for seed in SEEDS:
        lines.extend([f"## Primary profiles at seed {seed}", "", *table(summary, "primary", seed, arms, measures), ""])
    lines += ["## Delay per due vehicle by matched case (s)", "",
              "| Profile | Seed | "+" | ".join(map(display, arms))+" |", "| --- | --- |"+" ---: |"*len(arms)]
    for name in PROFILES:
        for seed in SEEDS:
            cells = [number(summary[name, seed, a]["mean_inclusive_s"]) for a in arms]
            lines.append(f"| {name} | {seed} | "+" | ".join(cells)+" |")
    lines += ["", *direction_table(results, arms)]
    lines += ["", "## HOLD advantage in reward units", "",
              "Only choices with HOLD and a legal switch contribute. Profiles without such choices are omitted.",
              "", "| Policy | Profile | n | Mean HOLD Q | Mean best switch Q | Mean switch Q | P05 | P25 | P50 | P75 | P95 |",
              "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for r in qrows:
        if r["urgency"] == "all":
            cells = [number(r[k]) for k in ("q_hold", "q_best", "q_mean", "p05", "p25", "p50", "p75", "p95")]
            lines.append(f"| {display(r['controller'])} | {r['scenario']} | {r['n']} | "+" | ".join(cells)+" |")
    return lines


def report(summary, qrows, results):
    lines = comparison_lines(summary, qrows, results, ARMS, "double_dqn_phase441.md", MEASURES)
    lines.extend(["", *branch_tables()])
    (ROOT/"results.md").write_text("\n".join(lines).rstrip()+"\n", encoding="utf8")


def main():
    results, decisions = load_cases()
    summary, deltas = summarize(results)
    qrows = list(advantages(decisions))
    for name, rows in (("matrix", results), ("summary", summary.values()), ("differences", deltas),
                       ("decisions", decisions), ("advantages", qrows)):
        export(ROOT/(name+".csv"), list(rows))
    report(summary, qrows, results)
    for arm in ARMS:
        print(display(arm), number(summary["primary", "all", arm]["mean_inclusive_s"]), badges(arm))
    scores = {}
    for key in (*BASE, "dqn", "double_dqn"):
        score = DELAY_S[key]
        arm = {"dqn": "best", "double_dqn": "double_best"}.get(key, key)
        scores[key] = summary["primary", "all", arm]["mean_inclusive_s"]
        assert round(scores[key], 2) == score
    assert winner(scores) == BEST


if __name__ == "__main__":
    main()
