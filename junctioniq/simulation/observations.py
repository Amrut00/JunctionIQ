"""Translate a junction context subscription into controller-visible measurements."""

from collections import deque
from statistics import fmean

import traci.constants as tc

from junctioniq.common.observations import Approach, Detection, DIRECTIONS, Observation, Signal


def signal(state: str, elapsed: float, links: dict) -> Signal:
    colors = {}
    for side in DIRECTIONS:
        codes = {state[i].lower() for key, i in links.items() if key[0] == side + "_in"}
        code, = codes
        colors[side] = {"g": "green", "y": "yellow", "r": "red"}[code]
    green = next((s for s in DIRECTIONS if colors[s] == "green"), None)
    yellow = next((s for s in DIRECTIONS if colors[s] == "yellow"), None)
    stage = f"{green}_green" if green else (f"{yellow}_yellow" if yellow else "all_red")
    return Signal(stage, green, colors, elapsed, elapsed if green else 0.0, green is None)


NEAR_M = 15
PASSAGE_M = 40


class Observer:
    def __init__(self, lengths: dict, distance: float, window: float, threshold: float):
        self.lengths = lengths
        self.distance = distance
        self.window = window
        self.threshold = threshold
        self.seen = set()
        self.inside = set()
        self.last_near = dict.fromkeys(DIRECTIONS)
        self.last_passage = dict.fromkeys(DIRECTIONS)
        self.entries = {s: deque() for s in DIRECTIONS}

    def sample(self, now: float, vehicles: dict, lights: Signal) -> Observation:
        groups = {s: [] for s in DIRECTIONS}
        inside = set()
        near = dict.fromkeys(DIRECTIONS, 0)
        for name, row in vehicles.items():
            lane = row[tc.VAR_LANE_ID]
            if lane not in self.lengths:
                continue
            length = self.lengths[lane]
            distance = max(0.0, length - row[tc.VAR_LANEPOSITION])
            region = min(length, self.distance)
            if distance > region:
                continue
            side, _, index = lane.split("_")
            if distance <= PASSAGE_M:
                inside.add(name)
                if name not in self.inside:
                    self.last_passage[side] = now
                if distance <= NEAR_M:
                    self.last_near[side] = now
                    near[side] += 1
            groups[side].append((int(index), row[tc.VAR_SPEED], row[tc.VAR_WAITING_TIME],
                                 min(region, distance + row[tc.VAR_LENGTH])))
            if name not in self.seen:
                self.seen.add(name)
                self.entries[side].append(now)

        self.inside = inside
        approaches = {}
        for side, rows in groups.items():
            events = self.entries[side]
            while events and events[0] <= now - self.window:
                events.popleft()
            counts, queues = [0] * 3, [0] * 3
            extent = 0.0
            for index, speed, _, rear in rows:
                counts[index] += 1
                if speed < self.threshold:
                    queues[index] += 1
                    extent = max(extent, rear)
            waits = [r[2] for r in rows]
            approaches[side] = Approach(
                len(rows), sum(queues), sum(queues), extent,
                fmean(r[1] for r in rows) if rows else 0.0,
                fmean(waits) if waits else 0.0, max(waits, default=0.0),
                len(events), 3600 * len(events) / min(now, self.window) if now else 0.0,
                tuple(counts), tuple(queues),
                Detection(near[side], self.last_near[side], self.last_passage[side])
                if self.distance >= PASSAGE_M else None)
        return Observation(now, "sumo", True, (), approaches, lights)
