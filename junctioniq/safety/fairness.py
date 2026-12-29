"""Observed service history and four-way deadline scheduling."""
from dataclasses import dataclass
from itertools import permutations

from junctioniq.common.observations import DIRECTIONS


@dataclass
class Service:
    start_s: float | None = None
    end_s: float | None = None
    red_s: float = 0
    since_service_s: float = 0
    demand_s: float = 0
    demand_red_s: float = 0
    remaining_s: float | None = None
    services: int = 0
    green_s: float = 0
    overrides: int = 0
    met: int = 0
    avoidable: int = 0
    unavoidable: int = 0
    cause: str | None = None
    extension_s: float = 0
    conflict: str | None = None


class Supervisor:
    def __init__(self, cfg):
        self.cfg = cfg
        self.history = {s: Service() for s in DIRECTIONS}
        self.maximum_red = 0
        self.demand = set()
        self.start("north", 0)

    def start(self, side: str, now: float):
        h = self.history[side]
        h.met += int(h.remaining_s is not None and h.remaining_s >= 0)
        h.services += 1
        h.start_s = now
        h.red_s = h.since_service_s = h.demand_red_s = h.extension_s = 0
        h.remaining_s = h.cause = h.conflict = None

    def observe(self, colors: dict, demand: set | None, extended: bool):
        """Credit the interval just executed to demand known at its start."""
        dt = self.cfg.step
        violations = []
        for side, h in self.history.items():
            green, red = colors[side] == "green", colors[side] == "red"
            h.green_s += dt if green else 0
            h.red_s = h.red_s + dt if red else 0
            h.since_service_s = 0 if green else h.since_service_s + dt
            if side in self.demand:
                h.demand_s += dt
                if red:
                    h.demand_red_s += dt
                    h.extension_s += dt if extended else 0
                    self.maximum_red = max(self.maximum_red, h.demand_red_s)
                    if h.demand_red_s > self.cfg.target and not h.cause:
                        if h.conflict:
                            h.cause = h.conflict
                            h.unavoidable += 1
                        else:
                            h.cause = "MISSED_RESERVATION"
                            h.avoidable += 1
                        violations.append((side, h.cause))
            present = side in (self.demand if demand is None else demand)
            if not present:
                h.demand_s = 0
            if not present or not red:
                h.demand_red_s = h.extension_s = 0
                h.cause = h.remaining_s = h.conflict = None
            else:
                h.remaining_s = self.cfg.target - h.demand_red_s
        if demand is not None:
            self.demand = demand
        return violations

    def blocked(self, previous: str):
        """Attribute deficits forced by at least one further locked all-red step."""
        cfg = self.cfg
        plans = self.orders(self.demand, previous, cfg.step)
        if not plans:
            return
        _, order = min(plans.values(), key=lambda item: item[0])
        for i, side in enumerate(order):
            h = self.history[side]
            earliest = cfg.step + i*(cfg.minimum + cfg.yellow + cfg.clearance)
            if h.demand_red_s + earliest > cfg.target:
                h.conflict = ("CLEARANCE_DELAY" if h.demand_red_s + cfg.step > cfg.target
                              else "SIMULTANEOUS_CLEARANCE_DEADLINES")

    def orders(self, sides: set, previous: str, delay: float):
        """Best (maximum lateness, order) for each possible first service."""
        cfg = self.cfg
        spacing = cfg.minimum + cfg.yellow + cfg.clearance
        offset = DIRECTIONS.index(previous) + 1

        def priority(s):
            return self.history[s].demand_red_s * -1, (DIRECTIONS.index(s)-offset) % 4

        ranked = sorted(sides, key=priority)
        result = {}
        for order in permutations(ranked):
            if not order:
                break
            late = max(delay + i*spacing + self.history[s].demand_red_s - cfg.target
                       for i, s in enumerate(order))
            if order[0] not in result or late < result[order[0]][0]:
                result[order[0]] = late, order
        return result
