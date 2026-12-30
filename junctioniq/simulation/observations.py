"""Translate a junction context subscription into controller-visible measurements."""

from collections import deque
from statistics import fmean

import traci.constants as tc

from junctioniq.common.observations import Approach, Detection, DIRECTIONS, Flow, Observation, Signal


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


class History:
    """Per-approach history. Times are boundaries of executed intervals."""
    def __init__(self):
        self.crossings = deque()
        self.queues = deque()
        self.last = None
        self.previous = None
        self.now = self.productive = self.idle = self.absence = 0
        self.demand = self.red = self.saturation = 0

    def sample(self, now, color, count, queue, extent, coverage, near, by_lane):
        dt = now - self.now
        self.now = now
        green = color == "green"
        crossed = sum(by_lane)
        if crossed:
            self.crossings.extend((now, i) for i, n in enumerate(by_lane) for _ in range(n))
            self.last = now
        while self.crossings and self.crossings[0][0] <= now - 10:
            self.crossings.popleft()
        self.queues.append((now, queue))
        while len(self.queues) > 1 and self.queues[1][0] <= now - 10:
            self.queues.popleft()
        t, q = self.queues[0]
        growth = (queue-q)/(now-t) if now > t else 0
        saturated = bool(queue and extent >= .9*coverage)
        previous = self.previous
        self.previous = (count, near, saturated)
        present = count and previous and previous[0]
        self.demand = self.demand + dt if present else 0
        self.red = self.red + dt if present and color == "red" else 0
        self.absence = 0 if green else self.absence + dt
        self.saturation = self.saturation + dt if saturated and previous and previous[2] else 0
        self.idle = self.idle + dt if green and near and previous and previous[1] and not crossed else 0
        if not green:
            self.productive = 0
        elif crossed or (self.last is not None and now-self.last < 5 and self.productive):
            self.productive += dt
        else:
            self.productive = 0
        return Flow(len(self.crossings), self.last, self.productive, self.idle, saturated,
                    self.saturation, self.demand, self.red, self.absence, growth, coverage)


class Observer:
    def __init__(self, lengths: dict, distance: float, window: float, threshold: float):
        self.lengths = lengths
        self.distance = distance
        self.window = window
        self.threshold = threshold
        self.history = {s: History() for s in DIRECTIONS}
        self.fronts = {}
        self.seen = set()
        self.inside = set()
        self.last_near = dict.fromkeys(DIRECTIONS)
        self.last_passage = dict.fromkeys(DIRECTIONS)
        self.entries = {s: deque() for s in DIRECTIONS}

    def sample(self, now: float, vehicles: dict, lights: Signal) -> Observation:
        groups = {s: [] for s in DIRECTIONS}
        inside = set()
        near = dict.fromkeys(DIRECTIONS, 0)
        crossed = {s: [0, 0, 0] for s in DIRECTIONS}
        fronts = {}
        for name, row in vehicles.items():
            lane = row[tc.VAR_LANE_ID]
            if lane.startswith(":") and name in self.fronts:
                origin, previous_lane = self.fronts[name]
                crossed[origin][previous_lane] += 1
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
                    fronts[name] = side, int(index)
            groups[side].append((int(index), row[tc.VAR_SPEED], row[tc.VAR_WAITING_TIME],
                                 min(region, distance + row[tc.VAR_LENGTH])))
            if name not in self.seen:
                self.seen.add(name)
                self.entries[side].append(now)

        self.fronts = fronts
        self.inside = inside
        approaches = {}
        for side, rows in groups.items():
            events = self.entries[side]
            while events and events[0] <= now - self.window:
                events.popleft()
            counts, queues = [0] * 3, [0] * 3
            boundary = [False]*3
            extent = 0.0
            for index, speed, _, rear in rows:
                counts[index] += 1
                if speed < self.threshold:
                    queues[index] += 1
                    extent = max(extent, rear)
                    boundary[index] |= rear >= .9*self.distance
            waits = [r[2] for r in rows]
            approaches[side] = Approach(
                len(rows), sum(queues), sum(queues), extent,
                fmean(r[1] for r in rows) if rows else 0.0,
                fmean(waits) if waits else 0.0, max(waits, default=0.0),
                len(events), 3600 * len(events) / min(now, self.window) if now else 0.0,
                tuple(counts), tuple(queues),
                Detection(near[side], self.last_near[side], self.last_passage[side])
                if self.distance >= PASSAGE_M else None,
                self.history[side].sample(now, lights.colors[side], len(rows), sum(queues),
                                          extent, self.distance, near[side], crossed[side]),
                tuple(sum(lane == i for _, lane in self.history[side].crossings) for i in range(3)),
                tuple(boundary))
        return Observation(now, "sumo", True, (), approaches, lights)
