"""Episode accounting, never included in a controller observation."""

from collections import Counter
from statistics import fmean, median

import numpy as np
import traci.constants as tc

from junctioniq.common.observations import DIRECTIONS
from .observations import Observer


class Episode:
    def __init__(self, routes, lengths, window, threshold, initial_signal):
        self.schedule = {v.get("id"): float(v.get("depart")) for v in routes}
        self.origin = {v.get("id"): v.find("route").get("edges").split()[0].removesuffix("_in")
                       for v in routes}
        self.observer = Observer(lengths, max(lengths.values()), window, threshold)
        self.threshold = threshold
        self.full = self.observer.sample(0, {}, initial_signal).approaches
        self.last_stage = initial_signal.stage
        self.time = 0.0
        self.inserted = {}
        self.travel = {}
        self.wait = {}
        self.delay = {}
        self.crossed = set()
        self.internal = set()
        self.skipped_internal = set()
        self.pending = set()
        self.active = set()
        self.queue_seconds = Counter()
        self.peaks = Counter()
        self.changes = self.collisions = self.teleports = 0

    def update(self, now, dt, events, rows, lights):
        self.time = now
        self.changes += self.last_stage != lights.stage
        self.last_stage = lights.stage
        self.collisions += len(events[tc.VAR_COLLISIONS])
        self.teleports += events[tc.VAR_TELEPORT_STARTING_VEHICLES_NUMBER]
        self.pending = set(events[tc.VAR_PENDING_VEHICLES])
        for name in events[tc.VAR_DEPARTED_VEHICLES_IDS]:
            self.inserted[name] = now - dt
            self.delay[name] = now - dt - self.schedule[name]
            self.wait[name] = 0.0
        for name in events[tc.VAR_ARRIVED_VEHICLES_IDS]:
            self.travel[name] = now - dt - self.inserted[name]
        self.active = set(rows)
        internal = set()
        for name, row in rows.items():
            lane = row[tc.VAR_LANE_ID]
            if lane.startswith(":"):
                internal.add(name)
            elif "_out_" in lane and name not in self.crossed:
                if name not in self.internal:
                    self.skipped_internal.add(name)
                self.crossed.add(name)
            # The insertion sample has no preceding driving interval.
            if row[tc.VAR_SPEED] < self.threshold and self.inserted[name] < now - dt:
                self.wait[name] += dt
        self.internal = internal
        self.full = self.observer.sample(now, rows, lights).approaches
        queues = {s: a.queue for s, a in self.full.items()}
        queues["total"] = sum(queues.values())
        for side, count in queues.items():
            self.queue_seconds[side] += count * dt
            self.peaks[side] = max(self.peaks[side], count)

    def summary(self, side="total") -> dict:
        ids = {v for v, origin in self.origin.items() if side in ("total", origin)}
        departed = ids.intersection(self.inserted)
        active = ids & self.active
        arrived = ids.intersection(self.travel)
        due = {v for v in ids if self.schedule[v] < self.time}
        waits = [self.wait[v] for v in sorted(departed)]
        delays = [self.delay[v] for v in sorted(departed)]
        queue = sum(a.queue for s, a in self.full.items() if side in ("total", s))
        pending_delay = sum(self.time - self.schedule[v] for v in ids & self.pending)
        inclusive = sum(waits) + sum(delays) + pending_delay
        crossings = len(ids & self.crossed)
        result = dict(scheduled=len(ids), due=len(due), departed=len(departed),
                      pending=len(ids & self.pending), active=len(active), arrived=len(arrived),
                      future=len(ids - due), outstanding_due=len(due - arrived),
                      remaining_scheduled=len(ids - arrived), unfinished=len(due - arrived),
                      unaccounted=len(due - active - arrived - self.pending),
                      crossed=crossings, throughput_vph=3600 * crossings / self.time if self.time else 0,
                      queue=queue, peak_queue=self.peaks[side],
                      mean_queue=self.queue_seconds[side] / self.time if self.time else 0.0,
                      stopped_vehicle_s=sum(waits), mean_wait_s=fmean(waits) if waits else 0.0,
                      median_wait_s=median(waits) if waits else 0.0,
                      p95_wait_s=float(np.percentile(waits, 95)) if waits else 0.0,
                      max_wait_s=max(waits, default=0.0),
                      mean_travel_s=fmean(self.travel[v] for v in arrived) if arrived else 0.0,
                      delayed=sum(x > 0 for x in delays),
                      mean_delay_s=fmean(delays) if delays else 0.0,
                      inserted_delay_s=sum(delays), pending_delay_s=pending_delay,
                      inclusive_delay_s=inclusive,
                      mean_inclusive_s=inclusive / len(due) if due else 0.0)
        if side == "total":
            result.update(signal_changes=self.changes, collisions=self.collisions,
                          teleports=self.teleports)
        return result
