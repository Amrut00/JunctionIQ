"""Experimental sensor history v1. One update per second, even during locks."""
import numpy as np

from junctioniq.common.observations import DIRECTIONS, Observation

LANE = ("discharges", "saturated", "load_age", "end_queue", "persistent")
LOCAL = (*(f"lane{i}_{key}" for i in range(3) for key in LANE),
         "load_age", "productive", "idle", "passage_age", "entries")
EXTRA = tuple(f"{side}.{key}" for side in DIRECTIONS for key in LOCAL) + (
    "multi_load", "clock_mod5")
DIVISORS = ([10, 1, 16, 20, 2] * 3 + [16, 45, 45, 10, 30]) * 4 + [1, 4]


class SensorHistory:
    def __init__(self):
        self.last_load = np.full((4, 4), -np.inf)
        self.ends = np.zeros((4, 3))
        self.streak = np.zeros((4, 3))
        self.previous = None
        self.multi = False

    def update(self, obs: Observation) -> np.ndarray:
        now = obs.time_s
        if now % 1 or (self.previous and now != self.previous.time_s + 1):
            raise ValueError("Expected consecutive one-second samples")
        if self.previous:
            green = self.previous.signal.green
            if green and green != obs.signal.green:
                i = DIRECTIONS.index(green)
                self.ends[i] = self.previous.approaches[green].lane_queues
                self.streak[i] = np.where(self.ends[i] >= 2, self.streak[i] + 1, 0)
        values = []
        for i, side in enumerate(DIRECTIONS):
            a = obs.approaches[side]
            f = a.flow
            if a.queue >= 8 or f.saturated_s >= 5:
                self.last_load[i, 3] = now
            for j in range(3):
                if a.lane_queues[j] >= 5 or a.lane_saturated[j]:
                    self.last_load[i, j] = self.last_load[i, 3] = now
                if not a.lane_counts[j]:
                    self.streak[i, j] = 0
                values.extend((a.lane_discharges[j], a.lane_saturated[j],
                               now - self.last_load[i, j], self.ends[i, j], self.streak[i, j]))
            last = a.detection.last_passage_s
            values.extend((now - self.last_load[i, 3], f.productive_s, f.occupied_idle_s,
                           10 if last is None else now - last, a.entries))
        count = np.count_nonzero(now - self.last_load[:, 3] <= 15)
        self.multi = bool(count >= (2 if self.multi else 3))
        self.previous = obs
        values.extend((self.multi, now % 5))
        return np.clip(np.divide(values, DIVISORS), 0, 1).astype(np.float32)
