"""Benchmark unpaced steps, then independently compare SUMO output across modes."""

import time
import xml.etree.ElementTree as ET
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from junctioniq.simulation.runner import Runner

MODES = ("simulation", "observe", "visual")


def measure(seed, mode):
    start = time.perf_counter()
    with Runner(seed, mode=mode) as r:
        obs, vis = [], []
        count = round(900 / r.dt)
        ready = time.perf_counter()
        for _ in range(count):
            r.step()
            if r.observation:
                obs.append(r.observation_ms)
            if r.visual:
                vis.append(r.visual_ms)
        wall = time.perf_counter() - ready
        print(seed, mode, f"{ready-start:.4f} {wall:.4f} {count/wall:.1f} {r.time/wall:.1f}",
              *(f"{np.mean(xs):.4f} {np.percentile(xs, 95):.4f}" if xs else "- -"
                for xs in (obs, vis)), flush=True)


def audit(seed, mode):
    with TemporaryDirectory() as tmp:
        with Runner(seed, mode=mode, output_dir=tmp) as r:
            schedule = (Path(r.tmp.name) / "schedule.rou.xml").read_bytes()
            r.step(round(900 / r.dt))
        trips = ET.parse(Path(tmp) / "trips.xml").getroot()
        if r.metrics:
            for v in trips:
                name = v.get("id")
                assert r.metrics.wait[name] == float(v.get("waitingTime")), name
                assert r.metrics.delay[name] == float(v.get("departDelay"))
                if float(v.get("arrival")) >= 0:
                    assert r.metrics.travel[name] == float(v.get("duration"))
            print(seed, mode, r.metrics.summary(), flush=True)
        # Ignore SUMO's header comment with temporary paths and wall time.
        tracks = (Path(tmp) / "tracks.xml").read_bytes().split(b"<fcd-export", 1)[1]
        return schedule, ET.tostring(trips), tracks


if __name__ == "__main__":
    print("seed mode startup_s wall_s steps/s sim_s/s obs_mean_ms obs_p95_ms vis_mean_ms vis_p95_ms")
    for seed in (42, 123, 2026):
        for mode in MODES:
            measure(seed, mode)
    for seed in (42, 123, 2026):
        baseline = audit(seed, "simulation")
        for mode in MODES[1:]:
            if audit(seed, mode) != baseline:
                raise ValueError(f"Replay differs for {seed} {mode}")
        print(seed, "identical schedule, trips and trajectories", flush=True)
