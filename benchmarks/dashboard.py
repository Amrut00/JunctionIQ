"""Serial matched extended schedules. Time processing separately from reporting."""

import ctypes
import json
from pathlib import Path
import sys
from time import perf_counter
import xml.etree.ElementTree as ET

import numpy as np

from junctioniq.simulation.runner import Runner, scene, load


def working_set():
    if sys.platform != "win32":
        return None
    # PROCESS_MEMORY_COUNTERS: cb, page faults, peak working set, working set, ...
    class Counters(ctypes.Structure):
        _fields_ = [("cb", ctypes.c_uint32), ("faults", ctypes.c_uint32),
                    ("sizes", ctypes.c_size_t * 8)]
    entry = Counters()
    if ctypes.windll.psapi.GetProcessMemoryInfo(ctypes.c_void_p(-1), ctypes.byref(entry),
                                               ctypes.sizeof(entry)):
        return round(entry.sizes[1] / 2**20, 2)


def size(value):
    return len(json.dumps(value, separators=(",", ":"), allow_nan=False).encode())


def measure(cfg, routes, mode):
    start = perf_counter()
    full = mode == "full"
    with Runner(scenario=cfg, routes=routes, mode="visual" if mode in ("visual", "full") else "observe",
                analytics=full, runtime=mode == "runtime") as r:
        times, extracts = [], []
        ready = perf_counter()
        for _ in range(1800):
            t = perf_counter()
            r.step()
            times.append(1000 * (perf_counter() - t))
            if full:
                extracts.append(r.analytics_ms)
        wall = perf_counter() - ready
        row = dict(scenario=cfg["name"], mode=mode, startup_s=ready-start, wall_s=wall,
                   sim_s_per_s=r.time/wall, mean_ms=float(np.mean(times)),
                   p95_ms=float(np.percentile(times, 95)), rss_mib=working_set(),
                   dashboard_bytes=size(r.visual) if r.visual else size(json.loads(r.observation.to_json())),
                   summary=r.metrics.summary())
        if full:
            a = r.analytics
            row.update(analytics_mean_ms=float(np.mean(extracts)),
                       analytics_p95_ms=float(np.percentile(extracts, 95)),
                       dashboard_bytes=size(a.dashboard()), history_bytes=size(a.charts()),
                       geometry_bytes=size(r.geometry), fairness=a.fairness(), group=a.group(),
                       history_count=len(a.history), lanes=a.lanes)
        if r.runtime and ET.tostring(r.runtime.replay_routes()) != ET.tostring(routes):
            raise ValueError("Runtime input mismatch")
        return row


if __name__ == "__main__":
    out = []
    for scenario in ("balanced", "heavy"):
        cfg = load(scenario, network="extended", seed=42)
        routes = scene.demand(cfg)
        for mode in ("observe", "visual", "full", "runtime"):
            row = measure(cfg, routes, mode)
            if mode == "observe":
                base = row
            elif row["summary"] != base["summary"]:
                print("Summary differs:", mode, row["summary"], flush=True)
                if mode != "runtime":
                    raise ValueError("Static instrumentation changed results")
            row["relative"] = row["wall_s"] / base["wall_s"]
            print(scenario, mode, row["wall_s"], row["summary"]["crossed"], flush=True)
            out.append(row)
    path = Path("outputs/dashboard.json")
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(out, allow_nan=False, indent=2), encoding="utf-8")
