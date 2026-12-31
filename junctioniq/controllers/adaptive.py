"""Incoming pressure and delay heuristic for an isolated junction."""
from dataclasses import dataclass
from math import isfinite

from junctioniq.common.catalog import NAMES
from junctioniq.common.observations import Approach, DIRECTIONS, Flow, Observation
from junctioniq.controllers import Action, DetectorUnavailable
from junctioniq.controllers.actuated import successors, usable
from junctioniq.safety import Timing
from junctioniq.safety.engine import detected


def unit(x: float) -> float:
    return max(0., min(1., x))


@dataclass(frozen=True)
class AdaptiveConfig:
    pressure: float = .55
    urgency: float = .35
    forecast: float = .10
    bias: float = .25
    productivity: float = .25
    saturation: float = .15
    horizon_s: float = 10
    recovery_cycles: float = 2

    def __post_init__(self):
        if any(type(x) not in (int, float) or not isfinite(x) for x in vars(self).values()):
            raise ValueError("Expected finite numbers")
        if (not 0 <= self.recovery_cycles <= 5 or not 5 <= self.horizon_s <= 15 or self.pressure <= 0
                or any(not 0 <= x <= 1 for k, x in vars(self).items() if k not in ("horizon_s", "recovery_cycles"))
                or abs(self.pressure+self.urgency+self.forecast-1) > 1e-9):
            raise ValueError("Invalid weights or horizon")


def validate(obs: Observation) -> None:
    try:
        if (not usable(obs) or detected(obs, obs.time_s, obs.signal.colors) is None
                or obs.signal.green not in (*DIRECTIONS, None)):
            raise DetectorUnavailable
        for a in obs.approaches.values():
            f = a.flow
            if (not isinstance(f, Flow) or type(f.saturated) is not bool
                    or type(f.discharges) is not int or f.coverage_m < 40
                    or a.extent_m > f.coverage_m or a.mean_wait_s > a.max_wait_s
                    or f.red_demand_s > min(f.demand_s, f.since_service_s)
                    or (f.discharges and f.last_discharge_s is None)
                    or any(type(x) not in (int, float) or not isfinite(x)
                           or (k != "growth_vps" and x < 0)
                           or (k.endswith("_s") and x > obs.time_s)
                           for k, x in vars(f).items() if k != "saturated"
                           and not (k == "last_discharge_s" and x is None))):
                raise DetectorUnavailable
    except (TypeError, ValueError, AttributeError, KeyError, OverflowError) as exc:
        raise DetectorUnavailable from exc


class Adaptive:
    name = NAMES["adaptive"]

    def __init__(self, config: AdaptiveConfig = AdaptiveConfig(), timing: Timing = Timing()):
        self.config = config
        self.timing = timing
        self.decision = None

    def features(self, a: Approach, now: float, green_s: float) -> dict:
        c, t, f, d = self.config, self.timing, a.flow, a.detection
        pressure = .75*unit(a.queue/18) + .25*unit(max(a.lane_queues)/9)
        pressure += (1-pressure)*c.saturation*unit(f.saturated_s/10)
        wait = (.4*a.mean_wait_s+.6*a.max_wait_s)/t.target
        deprivation = min(f.since_service_s, f.demand_s)/t.target
        urgency = unit(max(wait, deprivation))
        # Alternative indicators of approaching traffic, never added as vehicle counts.
        moving = a.vehicles-a.queue
        approaching = moving*unit(a.speed_mps*c.horizon_s/f.coverage_m)
        recent = d.last_passage_s is not None and now-d.last_passage_s <= 3
        arrivals = min(a.entries, a.rate_vph*c.horizon_s/3600)
        forecast = unit(max(approaching, arrivals, f.growth_vps*c.horizon_s,
                            int(recent and moving > 0))/6) if a.vehicles else 0.
        score = c.pressure*pressure+c.urgency*urgency+c.forecast*forecast
        age = now-f.last_discharge_s if f.last_discharge_s is not None else None
        if not green_s:
            state = "inactive"
        elif f.productive_s:
            state = "flowing"
        elif f.occupied_idle_s >= 15:
            state = "possible_blockage"
        elif green_s < t.minimum:
            state = "startup"
        else:
            state = "pause" if d.near else "open"
        return dict(score=score, pressure=pressure, urgency=urgency, forecast=forecast,
                    queue=a.queue, lane_peak=max(a.lane_queues), extent_m=a.extent_m,
                    vehicles=a.vehicles, mean_wait_s=a.mean_wait_s, max_wait_s=a.max_wait_s,
                    speed_mps=a.speed_mps, arrivals=arrivals, growth_vps=f.growth_vps,
                    near=d.near, saturated=f.saturated, saturated_s=f.saturated_s,
                    discharges=f.discharges, discharge_vps=f.discharges/min(10, now) if now else 0,
                    discharge_age_s=age, productive_s=f.productive_s, state=state,
                    idle_s=f.occupied_idle_s, demand_s=f.demand_s, since_service_s=f.since_service_s,
                    remaining_s=t.target-f.red_demand_s if a.vehicles and not green_s else None)

    def decide(self, observation: Observation) -> Action:
        self.decision = None
        validate(observation)
        o, t, c = observation, self.timing, self.config
        side, elapsed = o.signal.green, o.signal.green_s
        scores = {s: self.features(o.approaches[s], o.time_s, elapsed if side == s else 0)
                  for s in DIRECTIONS}
        rivals = [s for s in successors(side) if scores[s]["vehicles"]] if side else []
        action, penalty, slack = Action.HOLD, 0., None
        if not side:
            why = f"Wait through {o.signal.stage}."
        elif not rivals:
            why = f"Rest on {side} with no competing calls."
        elif elapsed < t.minimum:
            why = f"Retain {side} through minimum green ({elapsed:g}/{t.minimum:g} s)."
        else:
            here = scores[side]
            cost = t.yellow+t.clearance
            earliest = min(rivals, key=lambda s: scores[s]["remaining_s"])
            slack = scores[earliest]["remaining_s"]-cost
            # With less than one other minimum service slot, prefer the oldest call.
            urgent = c.urgency > 0 and slack <= t.minimum+cost
            best = earliest if urgent else max(rivals, key=lambda s: scores[s]["score"])
            target = scores[best]
            flow = unit(here["discharge_vps"]/.6) if here["state"] == "flowing" else 0
            if here["vehicles"]:
                penalty = (c.bias+c.productivity*flow)*cost/(cost+t.interval)
                # A releasing platoon ceases to count as queued immediately on startup.
                # Recover the clearance cost before relying on stationary counts alone.
                if (c.productivity and elapsed < c.recovery_cycles*cost
                        and (flow or here["near"])):
                    penalty = 1.
                if c.urgency:
                    penalty *= unit(slack/(t.minimum+cost))
            lead = target["score"]-here["score"]
            due = urgent and slack <= t.interval
            if due or not here["vehicles"] or lead > penalty:
                action = Action.request(best)
                why = f"Request {best}"
            else:
                why = f"Retain {side} over {best}"
            why += (f" with score advantage {lead:+.3f} for {best}, switch threshold {penalty:.3f}, "
                    f"{side} {here['state']} and {earliest} service slack {slack:g} s.")
        self.decision = dict(time_s=o.time_s, approach=side, phase=o.signal.stage,
                             elapsed_s=elapsed, scores=scores, penalty=penalty, slack_s=slack,
                             requested=action, reason="ADAPTIVE", explanation=why)
        return action
