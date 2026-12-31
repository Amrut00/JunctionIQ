"""Gap-based proposals using only public, aggregate detector observations."""
from math import isfinite

from junctioniq.common.catalog import NAMES
from junctioniq.common.observations import DIRECTIONS, Detection, Observation
from junctioniq.controllers import Action, DetectorUnavailable
from junctioniq.safety import Timing


def successors(side: str) -> tuple[str, ...]:
    index = DIRECTIONS.index(side)
    return DIRECTIONS[index+1:] + DIRECTIONS[:index]


def usable(obs: Observation) -> bool:
    if not obs or not obs.valid or obs.missing or not isfinite(obs.time_s):
        return False
    for side in DIRECTIONS:
        approach = obs.approaches.get(side)
        d = approach.detection if approach else None
        if (not isinstance(d, Detection) or type(d.near) is not int
                or not 0 <= d.near <= approach.vehicles
                or (d.near and d.last_near_s != obs.time_s)):
            return False
        for t in (d.last_near_s, d.last_passage_s):
            if t is not None and (type(t) not in (int, float) or not 0 <= t <= obs.time_s):
                return False
    return True


class VehicleActuated:
    name = NAMES["actuated"]

    def __init__(self, gap_s: float = 3, timing: Timing = Timing()):
        if (type(gap_s) not in (int, float) or not isfinite(gap_s)
                or gap_s <= 0 or gap_s % timing.step):
            raise ValueError("Passage gap must be positive and step aligned")
        self.gap_s = gap_s
        self.timing = timing
        self.decision = None

    def decide(self, observation: Observation) -> Action:
        self.decision = None
        if not usable(observation):
            raise DetectorUnavailable
        now = observation.time_s
        side = observation.signal.green
        elapsed = observation.signal.green_s
        counts = {s: a.vehicles for s, a in observation.approaches.items()}
        order = successors(side) if side else ()
        competing = [s for s in order if counts[s]]
        current = observation.approaches[side] if side else None
        d = current.detection if current else None
        recent = [t for t in (d.last_near_s, d.last_passage_s)
                  if t is not None and t >= now-elapsed] if d else []
        last = max(recent, default=None)
        gap = now-last if last is not None else elapsed
        action = Action.HOLD
        if not side:
            reason, explanation = "TRANSITION", "Wait for the executed green."
        elif not competing:
            reason = "REST_IN_GREEN" if counts[side] else "NO_DEMAND"
            explanation = "No competing call. Avoid a change and its clearance cost."
        elif elapsed < self.timing.minimum:
            reason, explanation = "MIN_GREEN_PENDING", "Keep the initial service interval."
        elif d.near:
            reason = "ACTIVE_QUEUE" if current.queue else "GREEN_EXTENSION"
            explanation = "Stop-line presence renews the passage timer."
        elif gap < self.gap_s:
            reason, explanation = "RECENT_PASSAGE", "The passage gap has not expired."
        else:
            reason = "GAP_OUT"
            action = Action.request(competing[0])
            explanation = f"Gap expired. Request {competing[0]} in cyclic order."
        self.decision = dict(time_s=now, approach=side, elapsed_s=elapsed, demand=counts,
                             competing=competing, skipped=list(order[:order.index(action.side)])
                             if action.side else [], near=d.near if d else None,
                             last_activity_s=last, gap_s=gap if side else None,
                             passage_gap_s=self.gap_s, reason=reason, explanation=explanation,
                             requested=action)
        return action
