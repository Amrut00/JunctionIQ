"""Development baseline. The 900 s horizon and drainage replay are separate."""

import argparse
from concurrent.futures import ProcessPoolExecutor
import csv
import json
from pathlib import Path
from statistics import mean, stdev
import subprocess
from tempfile import TemporaryDirectory
import time
import xml.etree.ElementTree as ET

from junctioniq.common.catalog import display
from junctioniq.simulation import four_way as scene
from junctioniq.simulation.demand import load, presets
from junctioniq.simulation.runner import Runner

SEEDS = (42, 123, 2026, 777, 999)
OUTPUT = Path("outputs/baseline")


def conserve(row):
    if (row["scheduled"] != row["due"] + row["future"]
            or row["due"] != row["departed"] + row["pending"]
            or row["departed"] != row["arrived"] + row["active"]
            or not row["arrived"] <= row["crossed"] <= row["departed"]
            or row["unaccounted"]):
        raise ValueError(f"Accounting mismatch: {row}")


def drain(r, directory, seconds):
    """Replay to the bound in native SUMO, checking the common horizon first."""
    root = Path(r.tmp.name)
    end = int(r.time) + seconds
    summary = directory / "summary.xml"
    cmd = [scene.binary("sumo"), "-c", scene.CONFIG, "-n", root / "cross.net.xml",
           "-r", f"{scene.SCENE / 'types.rou.xml'},{root / 'schedule.rou.xml'}",
           "--seed", str(r.cfg["seed"]), "--end", str(end), "--no-step-log",
           "--summary-output", summary, "--statistic-output", directory / "drain.xml"]
    subprocess.run(cmd, env=scene.ENV, timeout=90, check=True)
    rows = ET.parse(summary).getroot()
    horizon = rows[round(r.time / r.dt) - 1]
    totals = r.metrics.summary()
    for name, field in (("active", "running"), ("pending", "waiting"),
                        ("departed", "inserted"), ("arrived", "arrived")):
        if totals[name] != int(horizon.get(field)):
            raise ValueError(f"Native SUMO mismatch for {name}")
    tail = rows[-1]
    arrived, active, pending = (int(tail.get(k)) for k in ("arrived", "running", "waiting"))
    if arrived + active + pending != totals["scheduled"] or int(tail.get("discarded")):
        raise ValueError("Inconsistent drainage")
    clear = next((float(row.get("time")) + r.dt - r.time for row in rows
                  if int(row.get("arrived")) == totals["scheduled"]), None)
    return dict(bound_s=seconds, arrived=arrived, active=active, pending=pending,
                cleared_after_s=clear, **safety(directory / "drain.xml"))


def safety(path):
    stats = ET.parse(path)
    result = dict(collisions=int(stats.find("safety").get("collisions")),
                  teleports=int(stats.find("teleports").get("total")),
                  emergency_braking=int(stats.find("safety").get("emergencyBraking")))
    if result["collisions"] or result["teleports"]:
        raise ValueError(f"Investigate SUMO events {result}")
    return result


def run(case):
    scenario, seed = case
    with TemporaryDirectory() as tmp:
        directory = Path(tmp)
        stats = directory / "stats.xml"
        start = time.perf_counter()
        with Runner(seed, scenario=scenario, statistics=stats) as r:
            ready = time.perf_counter()
            for _ in range(9):
                r.step(round(100 / r.dt))
                conserve(r.metrics.summary())
            wall = time.perf_counter() - ready
            total = r.metrics.summary()
            by_side = {s: r.metrics.summary(s) for s in scene.SIDES}
            for row in by_side.values():
                conserve(row)
            if r.metrics.skipped_internal or total["collisions"] or total["teleports"]:
                raise ValueError(f"Inspect crossings and safety for {case}")
            drainage = drain(r, directory, 300) if total["outstanding_due"] else None
        if r.proc.returncode:
            raise RuntimeError(f"SUMO exit {r.proc.returncode}")
        total.update(safety(stats))
        return dict(scenario=scenario, seed=seed, controller_name=display("native"), parameters=r.cfg, seconds=r.time,
                    startup_s=ready-start, wall_s=wall, total=total, directions=by_side,
                    drainage=drainage)


def aggregate(rows):
    if len(rows) != len(presets()) * len(SEEDS):
        raise ValueError("Incorrect benchmark size")
    for scenario in presets():
        group = [r for r in rows if r["scenario"] == scenario]
        if sorted(r["seed"] for r in group) != sorted(SEEDS):
            raise ValueError(f"Missing or duplicate seeds for {scenario}")
        result = {"scenario": scenario}
        for row in group:
            if row["parameters"] != load(scenario, seed=row["seed"]) or row["seconds"] != 900:
                raise ValueError("Unexpected demand parameters or horizon")
            total = row["total"]
            conserve(total)
            for side in scene.SIDES:
                conserve(row["directions"][side])
            for key in ("scheduled", "departed", "pending", "active", "arrived", "crossed",
                        "stopped_vehicle_s", "inclusive_delay_s"):
                if total[key] != sum(row["directions"][s][key] for s in scene.SIDES):
                    raise ValueError(f"Directional mismatch for {key}")
            if total["inclusive_delay_s"] != sum(total[k] for k in (
                    "stopped_vehicle_s", "pending_delay_s", "inserted_delay_s")):
                raise ValueError("Inconsistent delay")
            tail = row["drainage"]
            if tail and (sum(tail[k] for k in ("active", "pending", "arrived")) != total["due"]
                         or tail["arrived"] < total["arrived"] or tail["bound_s"] != 300):
                raise ValueError("Drainage mismatch")
        for key in (*group[0]["total"], "wall_s", "startup_s"):
            xs = [r[key] if key in r else r["total"][key] for r in group]
            result[key + "_mean"] = round(mean(xs), 5)
            result[key + "_sd"] = round(stdev(xs), 5)
        yield result


def export(results):
    summary = [dict(row, controller_name=display("native")) for row in aggregate(results)]
    with (OUTPUT / "summary.csv").open("w", newline="", encoding="utf8") as f:
        writer = csv.DictWriter(f, fieldnames=summary[0])
        writer.writeheader()
        writer.writerows(summary)
    with (OUTPUT / "drainage.csv").open("w", newline="", encoding="utf8") as f:
        writer = csv.writer(f)
        writer.writerow(["scenario", "cleared_runs", "active_mean", "active_sd",
                         "pending_mean", "pending_sd", "remaining_mean", "remaining_sd"])
        for scenario in presets():
            tails = [row["drainage"] for row in results if row["scenario"] == scenario]
            active = [t["active"] if t else 0 for t in tails]
            pending = [t["pending"] if t else 0 for t in tails]
            remaining = [a + p for a, p in zip(active, pending)]
            writer.writerow([scenario, remaining.count(0), *(
                round(stat(xs), 5) for xs in (active, pending, remaining) for stat in (mean, stdev))])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, default=1)
    args = parser.parse_args()
    OUTPUT.mkdir(parents=True, exist_ok=True)
    cases = [(s, seed) for s in presets() for seed in SEEDS]
    paths = {case: OUTPUT / f"{case[0]}-{case[1]}.json" for case in cases}
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        for case, row in zip(cases, pool.map(run, cases)):
            paths[case].write_text(json.dumps(row, allow_nan=False, indent=2), encoding="utf-8")
            print(*case, row["total"]["arrived"], round(row["wall_s"], 3), flush=True)
    results = [json.loads(p.read_text()) for p in paths.values()]
    export(results)


if __name__ == "__main__":
    main()
