"""Versioned, sensor-only numerical contract."""
from math import isfinite

import numpy as np

from junctioniq.common.observations import DIRECTIONS, Observation

LOCAL = ("count0", "count1", "count2", "queue0", "queue1", "queue2",
         "extent", "speed", "mean_wait", "max_wait", "arrivals", "growth",
         "near", "discharge", "saturated", "saturated_time", "since_service",
         "demand_age", "remaining", "residual", "available")
GLOBAL = (*(f"{color}_{s}" for color in ("green", "yellow") for s in DIRECTIONS),
          "all_red", "elapsed", "mandatory")
NAMES = tuple(f"{s}.{k}" for s in DIRECTIONS for k in LOCAL) + GLOBAL
SCALES = np.array([20]*6 + [100, 16, 90, 180, 3600, 2, 1, 3, 1, 90, 90, 900, 90, 60, 1])
LOW = np.array([-1 if k.endswith(".growth") else 0 for k in NAMES], dtype=np.float32)


class Encoder:
    def __init__(self):
        self.clipped = np.zeros(len(NAMES), dtype=np.int64)
        self.samples = 0
        self.residual = dict.fromkeys(DIRECTIONS, 0)
        self.previous = None

    def track(self, obs: Observation):
        """Track service ends at sensor cadence, including forced handovers."""
        if self.previous and self.previous.signal.green != obs.signal.green:
            side = self.previous.signal.green
            if side and self.previous.valid and side not in self.previous.missing:
                a = self.previous.approaches.get(side)
                self.residual[side] = a.queue if a else 0
        self.previous = obs

    def encode(self, obs: Observation) -> np.ndarray:
        signal = obs.signal
        vector = np.zeros(len(NAMES), dtype=np.float64)
        for i, side in enumerate(DIRECTIONS):
            a = obs.approaches.get(side)
            if not obs.valid or side in obs.missing or not a or not a.flow or not a.detection:
                continue
            f = a.flow
            try:
                values = (*a.lane_counts, *a.lane_queues, a.extent_m, a.speed_mps,
                          a.mean_wait_s, a.max_wait_s, a.rate_vph, f.growth_vps,
                          int(a.detection.near > 0), f.discharges / min(10, obs.time_s) if obs.time_s else 0,
                          int(f.saturated), f.saturated_s, f.since_service_s, f.demand_s,
                          90-f.red_demand_s, self.residual[side], 1)
                if len(values) == len(LOCAL) and all(map(isfinite, values)):
                    vector[i*len(LOCAL):(i+1)*len(LOCAL)] = values / SCALES
            except (TypeError, ValueError, OverflowError):
                continue
        colors = signal.colors
        red = all(colors[s] == "red" for s in DIRECTIONS)
        minimum = 10 if signal.green else 6 if red else 3
        age = signal.elapsed_s
        vector[-len(GLOBAL):] = [
            *(colors[s] == color for color in ("green", "yellow") for s in DIRECTIONS),
            red, age/45, max(0, minimum-age)/10]
        if not np.isfinite(vector).all():
            raise ValueError("Invalid signal timing")
        self.samples += 1
        self.clipped += (vector < LOW) | (vector > 1)
        return np.clip(vector, LOW, 1).astype(np.float32)
