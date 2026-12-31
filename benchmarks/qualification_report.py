"""Checked matched qualification report. Positive differences mean higher values."""
from collections import Counter
from hashlib import sha256
import json
from statistics import fmean

import numpy as np

from benchmarks.qualification import ARMS, HASHES, PROFILES, ROOT, SEEDS, case, inputs, validate_case

GROUPS = {**{key: (key,) for key in ARMS}, "Scheduled": ARMS[2:4], "Independent": ARMS[4:]}
LIMITS = {"mean_wait_s": 1, "p95_wait_s": 2, "max_wait_s": 5, "worst_direction_s": 1,
          "fair_hour": 1, "over_120": 1, "over_180": .5, "over_300": .25}
FIELDS = [
    ("Delay,veh/h,Wait,P95,Max,Peak Q,Pending,Worst",
     "mean_inclusive_s throughput_vph mean_wait_s p95_wait_s max_wait_s peak_queue pending worst_direction_s"),
    (">120,>180,>300,Misses,Fair/h,Voluntary %,Supervised %,Transition,Wasted,Safety,Red >90",
     "over_120 over_180 over_300 missed fair_hour voluntary_pct supervised_pct transition_s unused_green_s safety_overrides deadlines")]


def checked():
    records = {}
    for cfg, xml in inputs():
        n, s = cfg["name"], cfg["seed"]
        for k in ARMS:
            item = json.loads(case(n, s, k).read_text())
            validate_case(item["rows"], n, s, k, sha256(xml).hexdigest())
            t = item["rows"][0]
            if k in ARMS[2:]:
                counts = Counter(item["counts"])
                if (item["model"] != HASHES[k[1:]] or t["avoidable"] or
                        counts["neural_hold"] + counts["neural_switch"] != counts["review"]
                        or counts["review"]+counts["mandatory"] != len(item["latency"])
                        or (k.startswith("I") and counts["scheduled"])):
                    raise ValueError((n, s, k))
            if k != "native" and t["deadlines"]:
                raise ValueError(("Service breach", n, s, k))
            records[n, s, k] = item
    return records


def interval(delta):
    if delta.shape != (10, 10):
        raise ValueError("Expected ten matched seed blocks")
    idx = np.random.default_rng(446).integers(0, 10, (10000, 10))
    return np.percentile(delta.mean(axis=1)[idx].mean(axis=1), [2.5, 97.5]).tolist()


def gates(scheduled, independent, upper, locked_delta):
    checks = {"delay": independent["mean_inclusive_s"] <= .99*scheduled["mean_inclusive_s"],
              "confidence": upper < 0, "locked_delay": locked_delta < 0,
              "throughput": independent["throughput_vph"] >= .995*scheduled["throughput_vph"]}
    checks.update({m: independent[m]-scheduled[m] <= cap for m, cap in LIMITS.items()})
    return checks


def table(lines, columns, rows):
    lines.extend(["", "| "+" | ".join(columns)+" |", "|"+" --- |"*len(columns)])
    for row in rows:
        if len(row) != len(columns):
            raise ValueError(row)
        lines.append("| "+" | ".join("—" if v is None else f"{v:.3f}" if isinstance(v, float)
                                      else str(v) for v in row)+" |")
    lines.append("")


def report():
    records = checked()
    lines = ["# Phase 4.4.6 · Matched measurements", "",
             "[Protocol and units](independent_qualification.md). Native = V1, saturation = V5. "
             "S and I denote scheduled and independent. Numeric suffixes are learner seeds."]
    summary = {}
    for profile in ("primary", *PROFILES):
        names = PROFILES[:10] if profile == "primary" else [profile]
        summary[profile] = {}
        lines.append("## "+profile)
        decisions = []
        for group, keys in GROUPS.items():
            items = [v for (n, _, k), v in records.items() if n in names and k in keys]
            rows = [v["rows"][0] for v in items]
            scores = {}
            for _, fields in FIELDS:
                for m in fields.split():
                    values = [r[m] for r in rows if r.get(m) is not None]
                    scores[m] = fmean(values) if values else None
            for m in ("voluntary", "supervised"):
                total = sum(r["completed_greens"] for r in rows)
                scores[m+"_pct"] = (100*sum(r[m] for r in rows)/total
                                    if total and rows[0].get(m) is not None else None)
            summary[profile][group] = scores
            if group not in ARMS[:2]:
                c = Counter()
                for v in items:
                    c.update(v["counts"])
                durations = [x for v in items for x in v["latency"]]
                decisions.append([group, len(items), c["single_hold"], c["single_switch"],
                                  c["scheduled"], c["neural_hold"], c["neural_switch"], c["mandatory"],
                                  len(durations)/len(items), len(durations)/len(items)/900,
                                  fmean(durations) if durations else None,
                                  float(np.percentile(durations, 95)) if durations else None])
        for labels, fields in FIELDS:
            table(lines, ["Arm", *labels.split(",")], [[k, *[v[m] for m in fields.split()]]
                  for k, v in summary[profile].items()])
        table(lines, "Arm,Runs,Forced H,Forced switch,Clock H,Neural H,Neural switch,Required destination,Calls/run,Hz,Mean µs,P95 µs".split(","), decisions)

    def matrix(k):
        return np.array([[fmean(records[n, s, a]["rows"][0]["mean_inclusive_s"] for a in GROUPS[k])
                          for n in PROFILES[:10]] for s in SEEDS])

    lines.append("## Paired primary differences in delay")
    contrasts = []
    for k in ("Independent", "I42", "I123", "Scheduled", "S42", "S123"):
        for ref in ("native", "saturation", *({"Independent": ["Scheduled"], "I42": ["S42"],
                                              "I123": ["S123"]}.get(k, []))):
            d = matrix(k)-matrix(ref)
            contrasts.append([k, ref, float(d.mean()), float(100*d.mean()/matrix(ref).mean()),
                              *interval(d), int((d > 0).sum())])
    table(lines, ["Arm", "Reference", "Δ s", "Δ %", "Lower", "Upper", "Worse /100"], contrasts)
    p = summary["primary"]
    upper = interval(matrix("Independent")-matrix("Scheduled"))[1]
    checks = gates(p["Scheduled"], p["Independent"], upper, p["I123"]["mean_inclusive_s"]-p["S123"]["mean_inclusive_s"])
    locked = gates(p["S123"], p["I123"], upper, -1)
    checks.update({"123_"+m: locked[m] for m in ("throughput", *LIMITS)})
    mode = "independent" if all(checks.values()) else "scheduled"
    result = dict(mode=mode, checkpoint="B-123", checks=checks, contrasts=contrasts, scores=summary)
    (ROOT/"summary.json").write_text(json.dumps(result, allow_nan=False, indent=2))
    (ROOT/"results.md").write_text("\n".join(lines).rstrip()+"\n", encoding="utf8")
    print(mode, checks)
    print(contrasts[:3])


if __name__ == "__main__":
    report()
