"""Half-second boundary state machine. No simulator dependency."""
from copy import copy, deepcopy
from collections import Counter, deque
from dataclasses import asdict, dataclass
from math import isfinite
from time import perf_counter_ns

from junctioniq.common.observations import DIRECTIONS, Observation
from junctioniq.controllers import Action, Controller, DetectorUnavailable
from .fairness import Supervisor


@dataclass(frozen=True)
class Timing:
    minimum: float = 10
    maximum: float = 45
    yellow: float = 3
    clearance: float = 6
    interval: float = 5
    step: float = .5
    target: float = 90
    timeout: float = 30

    def __post_init__(self):
        if self.step != .5 or any(type(x) not in (int, float) or not isfinite(x)
                                 or x <= 0 or x % self.step for x in asdict(self).values()):
            raise ValueError("Expected positive half-second timings and 0.5 s steps")
        if self.minimum > self.maximum or self.yellow < 3 or self.clearance < 6:
            raise ValueError("Incompatible green bounds or insufficient intergreen")
        if self.target < 3*(self.minimum+self.yellow) + 4*self.clearance:
            raise ValueError("Target infeasible for sustained four-way demand")


def detected(obs: Observation, now: float, colors: dict) -> set | None:
    try:
        if (not isinstance(obs, Observation) or obs.valid is not True or obs.missing
                or obs.time_s != now or set(obs.approaches) != set(DIRECTIONS)
                or obs.signal.colors != colors
                or obs.signal.green != next((s for s in DIRECTIONS if colors[s] == "green"), None)):
            return None
        for a in obs.approaches.values():
            counts = (a.vehicles, a.halting, a.queue, a.entries, *a.lane_counts, *a.lane_queues)
            if (any(type(x) is not int or x < 0 for x in counts)
                    or len(a.lane_counts) != 3 or len(a.lane_queues) != 3
                    or sum(a.lane_counts) != a.vehicles or sum(a.lane_queues) != a.queue
                    or a.halting > a.vehicles or any(q > n for q, n in zip(a.lane_queues, a.lane_counts))
                    or any(not isfinite(x) or x < 0 for x in
                           (a.extent_m, a.speed_mps, a.mean_wait_s, a.max_wait_s, a.rate_vph,
                            obs.signal.elapsed_s, obs.signal.green_s))):
                return None
        return {s for s, a in obs.approaches.items() if a.vehicles}
    except (TypeError, AttributeError, ValueError, OverflowError):
        return None


REASONS = {
    "MIN_GREEN_ACTIVE": "Finish mandatory green before changing.",
    "HOLD_ACCEPTED": "Continue without resetting the timer.",
    "TRANSITION_ACCEPTED": "Begin yellow for the reserved successor.",
    "YELLOW_ACTIVE": "Complete the outgoing yellow.",
    "CLEARANCE_ACTIVE": "Maintain minimum all-red.",
    "CLEARANCE_VERIFIED": "Release after verified rear clearance.",
    "JUNCTION_OCCUPIED": "Extend all-red for remaining traffic.",
    "CLEARANCE_UNKNOWN": "Clearance data unavailable. Maintain all-red.",
    "MAX_GREEN_REACHED": "Competition requires termination now.",
    "FAIRNESS_OVERRIDE": "Reserve the earliest feasible service order.",
    "SERVICE_DEADLINE_RISK": "Another step would endanger service.",
    "NO_COMPETING_DEMAND": "Rest or reject an empty destination.",
    "INVALID_ACTION": "Unknown or missing proposal.",
    "CONTROLLER_ERROR": "Policy raised an exception.",
    "SENSOR_FAILURE": "Invalid or stale detector sample.",
    "FALLBACK_ACTIVE": "Use bounded cyclic service through the interlocks.",
    "RATE_LIMIT": "Ignore an off-cadence proposal.",
    "SIGNAL_MISMATCH": "Unexpected signal state. Stop the episode.",
    "CLEARANCE_TIMEOUT": "Clearance not verified within the extension budget.",
}
AUTO = object()


class Engine:
    def __init__(self, controller: Controller, cfg=Timing(), capacity=4096):
        if type(capacity) is not int or capacity <= 0:
            raise ValueError("A positive bounded log capacity is required")
        self.cfg, self.controller = cfg, controller
        self.name = str(controller.name)[:128]
        self.now = self.since = 0
        self.stage, self.side, self.next = "green", "north", None
        self.service = Supervisor(cfg)
        self.log = deque(maxlen=capacity)
        self.transitions = deque(maxlen=capacity)
        self.counts = Counter()
        self.extra_s = self.processing_ns = 0
        self.policy_ns = 0
        self.fault = None

    @property
    def elapsed(self):
        return self.now - self.since

    @property
    def colors(self):
        return {s: self.stage if self.stage in ("green", "yellow") and self.side == s
                else "red" for s in DIRECTIONS}

    @property
    def mandatory(self):
        limit = {"green": self.cfg.minimum, "yellow": self.cfg.yellow,
                 "all_red": self.cfg.clearance}.get(self.stage, 0)
        return max(0, limit - self.elapsed)

    def change(self, stage, reason, side=None):
        self.transitions.append(dict(time_s=self.now, previous=self.stage, side=self.side,
                                     duration_s=self.elapsed, stage=stage, next=side or self.next,
                                     reason=reason, explanation=REASONS[reason]))
        self.counts["transitions"] += 1
        self.since, self.stage = self.now, stage
        if stage == "green":
            self.side, self.next = side, None
            self.service.start(side, self.now)
            self.counts["handovers"] += 1
        if stage == "yellow":
            self.service.history[self.side].end_s = self.now

    def fail(self, reason):
        if not self.fault:
            self.fault = reason
            self.change("fault", reason)

    def legal_green(self, obs: Observation) -> tuple[Action, ...]:
        """Dry-run this pending green boundary against isolated mutable state."""
        if self.stage != "green" or obs.time_s != self.now + self.cfg.step or obs.time_s % self.cfg.interval:
            raise ValueError("Expected an on-grid pending green sample")
        preview = copy(self)
        preview.service = deepcopy(self.service)
        preview.counts = self.counts.copy()
        preview.log, preview.transitions = deque(), deque()
        event = preview.tick(obs, proposal=Action.HOLD)
        if event["fallback"]:
            return (Action.HOLD,)
        return tuple(a for a, valid in event["legal"].items() if valid and a.side != self.side)

    def tick(self, obs: Observation | None, clear: bool | None = None, proposal=AUTO):
        """Finish exactly one interval. Explicit proposals support replay and abuse tests."""
        if self.fault:
            raise RuntimeError(self.fault)
        start = perf_counter_ns()
        cfg = self.cfg
        self.now += cfg.step
        old = self.stage
        elapsed = self.elapsed
        side = self.side
        demand = detected(obs, self.now, self.colors)
        violations = self.service.observe(self.colors, demand, old == "waiting")
        due = self.now % cfg.interval == 0
        detail = None
        requested = proposal
        fallback = None
        if demand is None:
            fallback = "SENSOR_FAILURE"
        elif due and proposal is AUTO:
            try:
                public = deepcopy(obs)
                began = perf_counter_ns()
                try:
                    requested = self.controller.decide(public)
                finally:
                    self.policy_ns += perf_counter_ns() - began
                    self.counts["calls"] += 1
                detail = getattr(self.controller, "decision", None)
            except DetectorUnavailable:
                fallback = "SENSOR_FAILURE"
            except Exception:
                fallback = "CONTROLLER_ERROR"
        action = requested if isinstance(requested, Action) else None
        attempted = due or proposal is not AUTO
        if attempted and not fallback and action is None:
            fallback = "INVALID_ACTION"
        if fallback:
            self.counts["fallbacks"] += 1
        if demand is None:
            demand = set(DIRECTIONS)
        target = action.side if action else None
        deadlines = {s: h.remaining_s for s, h in self.service.history.items()}
        legal = set()
        override = None
        applied = Action.HOLD
        plan = {}
        if old == "green":
            others = demand - {side}
            delay = cfg.yellow + cfg.clearance
            plan = self.service.orders(others, side, delay + self.mandatory)
            best = min(plan, key=lambda s: plan[s][0], default=None)
            forced = bool(others) and elapsed >= cfg.maximum
            urgent = bool(best) and not self.mandatory and plan[best][0] + cfg.step > 0
            choices = {s for s in plan if plan[s][0] <= 0}
            if not choices and best:
                choices.add(best)
            if due and not (forced or urgent):
                legal.update((Action.HOLD, Action.request(side)))
            if due and not self.mandatory:
                legal.update(Action.request(s) for s in choices)
            chosen = None
            reason = "HOLD_ACCEPTED"
            if self.mandatory:
                reason = "MIN_GREEN_ACTIVE"
            elif not others:
                reason = "NO_COMPETING_DEMAND"
            elif forced or urgent:
                chosen = target if due and not fallback and target in choices and not urgent else best
                reason = "MAX_GREEN_REACHED" if forced else "SERVICE_DEADLINE_RISK"
                if urgent:
                    legal.intersection_update({Action.request(best)})
                if fallback or not due or target != chosen:
                    override = "safety" if forced else "fairness"
            elif (fallback and (due or fallback == "SENSOR_FAILURE")
                  and elapsed >= min(cfg.maximum, max(cfg.minimum, 20))):
                chosen = min(others, key=lambda s: (DIRECTIONS.index(s)-DIRECTIONS.index(side)) % 4)
                if chosen not in choices:
                    chosen = best
                reason = "FALLBACK_ACTIVE"
                override = "fallback"
            elif due and target and target != side:
                if target not in others:
                    reason = "NO_COMPETING_DEMAND"
                elif target not in choices:
                    chosen, reason, override = best, "FAIRNESS_OVERRIDE", "fairness"
                else:
                    chosen, reason = target, "TRANSITION_ACCEPTED"
            if chosen:
                self.next = chosen
                applied = Action.request(chosen)
                self.change("yellow", reason)
        elif old == "yellow":
            reason = "YELLOW_ACTIVE"
            if not self.mandatory:
                self.change("all_red", reason)
        else:
            reason = "CLEARANCE_ACTIVE"
            if old == "waiting":
                self.extra_s += cfg.step
            if not self.mandatory:
                if clear is True:
                    others = demand - {side}
                    plan = self.service.orders(others, side, 0)
                    chosen = self.next
                    reason = "CLEARANCE_VERIFIED"
                    if others and (chosen not in others or plan[chosen][0] > 0):
                        chosen = min(plan, key=lambda s: plan[s][0])
                        if chosen != self.next:
                            reason, override = "FAIRNESS_OVERRIDE", "fairness"
                    elif not others and side in demand:
                        chosen = side
                    applied = Action.request(chosen)
                    self.change("green", reason, chosen)
                else:
                    self.service.blocked(side)
                    reason = "JUNCTION_OCCUPIED" if clear is False else "CLEARANCE_UNKNOWN"
                    if old != "waiting":
                        self.change("waiting", reason)
                    elif elapsed >= cfg.timeout:
                        reason = "CLEARANCE_TIMEOUT"
                        self.fail(reason)
        accepted = bool(action in legal and not fallback)
        if attempted:
            self.counts["accepted" if accepted else "rejected"] += 1
        if override:
            self.counts[override] += 1
            if override == "fairness":
                self.service.history[applied.side].overrides += 1
        if attempted and not due and not fallback and not override and old == self.stage:
            reason = "RATE_LIMIT"
        record = None
        if attempted or fallback or override or violations or old != self.stage:
            if action:
                raw = action.value
            elif type(requested) in (float, str) or (type(requested) is int and requested.bit_length() < 128):
                raw = str(requested)[:64]
            else:
                raw = None if requested is AUTO or requested is None else "invalid"
            record = dict(time_s=self.now, controller=self.name, phase=old, approach=side,
                          elapsed_s=elapsed, requested=raw,
                          requested_next=target, reserved=self.next, accepted=accepted if attempted else None,
                          applied=applied, stage=self.stage, reason=fallback or reason,
                          explanation=REASONS[fallback or reason], fallback=fallback,
                          execution=reason, override=override, legal={a: a in legal for a in Action},
                          constraints=asdict(cfg), orders=plan, violations=violations,
                          remaining_s=deadlines, clearance=clear,
                          demand=sorted(demand))
            if detail is not None:
                record["policy"] = deepcopy(detail)
            elif fallback == "SENSOR_FAILURE":
                record["policy"] = dict(reason="DETECTOR_UNAVAILABLE",
                                        explanation="Supervisor withheld an invalid observation.")
            self.log.append(record)
        self.processing_ns += perf_counter_ns() - start
        self.counts["ticks"] += 1
        return record
