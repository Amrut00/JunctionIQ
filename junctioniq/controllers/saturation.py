"""Experimental service budgets using aggregate detector observations only."""
from junctioniq.common.catalog import NAMES
from junctioniq.common.observations import DIRECTIONS, Observation
from junctioniq.controllers import Action, DetectorUnavailable
from junctioniq.controllers.actuated import successors
from junctioniq.controllers.adaptive import Adaptive, validate
from junctioniq.safety import Timing


class SaturationAware(Adaptive):
    name = NAMES["saturation"]

    def __init__(self, *, lane: bool = True, protect: bool = True, interval: float = 1):
        super().__init__()
        self.clock = Timing(interval=interval)
        self.lane = lane
        self.protect = protect
        self.loaded_until = dict.fromkeys(DIRECTIONS, -1.)
        self.lane_until = {s: [-1.]*3 for s in DIRECTIONS}
        self.residual = {s: [0]*3 for s in DIRECTIONS}
        self.current = None
        self.last_queues = (0, 0, 0)
        self.congested = False

    def observe(self, obs: Observation) -> str:
        validate(obs)
        now, current = obs.time_s, obs.signal.green
        for a in obs.approaches.values():
            if (not isinstance(a.lane_discharges, tuple) or not isinstance(a.lane_saturated, tuple)
                    or len(a.lane_discharges) != 3 or len(a.lane_saturated) != 3
                    or any(type(x) is not int or x < 0 for x in a.lane_discharges)
                    or any(type(x) is not bool for x in a.lane_saturated)
                    or sum(a.lane_discharges) != a.flow.discharges):
                raise DetectorUnavailable
        # Record residuals on observed loss of green, including forced changes.
        if self.current and self.current != current:
            old = self.residual[self.current]
            self.residual[self.current] = [min(2, n+1) if q >= 2 else 0
                                           for n, q in zip(old, self.last_queues)]
        self.current = current
        if current:
            self.last_queues = obs.approaches[current].lane_queues
        for s, a in obs.approaches.items():
            if a.queue >= 8 or a.flow.saturated_s >= 5:
                self.loaded_until[s] = now + 15
            if self.lane:
                for i, q in enumerate(a.lane_queues):
                    if q >= 5 or a.lane_saturated[i]:
                        self.lane_until[s][i] = now + 15
                        self.loaded_until[s] = now + 15
                    if not a.lane_counts[i]:
                        self.residual[s][i] = 0
        loaded = sum(t >= now for t in self.loaded_until.values())
        self.congested = loaded >= (2 if self.congested else 3)
        if self.congested:
            return "congested"
        counts = [a.vehicles for a in obs.approaches.values()]
        if sum(counts) < 5:
            return "low"
        return "concentrated" if max(counts) >= .6*sum(counts) else "moderate"

    def decide(self, observation: Observation) -> Action:
        self.decision = None
        mode = self.observe(observation)
        now, side = observation.time_s, observation.signal.green
        # The original score, weights and normal five-second cadence are retained.
        if not self.congested and now % self.timing.interval:
            return Action.HOLD
        action = super().decide(observation)
        d = self.decision
        d.update(mode=mode, reason="SATURATION_AWARE")
        for k, score in d["scores"].items():
            score["residual"] = list(self.residual[k])
            score["lane_discharge"] = observation.approaches[k].lane_discharges
        if not self.congested or not self.protect or d["slack_s"] is None:
            d["explanation"] = f"{mode.capitalize()} demand. " + d["explanation"]
            return action

        t = self.clock
        cost = t.yellow + t.clearance
        a = observation.approaches[side]
        rivals = [k for k in successors(side) if d["scores"][k]["vehicles"]]
        rival = min(rivals, key=lambda k: d["scores"][k]["remaining_s"])
        # Red spans three other greens, three yellows and four all-red intervals.
        nominal = (t.target - 3*t.yellow - 4*t.clearance)/3
        persistent = self.lane and any(
            a.lane_counts[i] >= 2 and (self.lane_until[side][i] >= now or self.residual[side][i] == 2)
            and a.lane_discharges[i] for i in range(3))
        budget = min(t.maximum, nominal + (2 if persistent else 0))
        flowing = a.vehicles and a.flow.productive_s > 0
        slack = d["slack_s"]
        elapsed = d["elapsed_s"]
        d.update(budget_s=budget, lane_recovery=bool(persistent), penalty=None)
        if slack < t.interval:
            why = f"Request {rival} before its service target."
        elif not a.vehicles:
            why = f"Request {rival} because {side} cleared."
        elif flowing and elapsed < budget:
            rival = None
            why = f"Extend {side} while fronts are crossing."
        elif elapsed >= budget:
            why = f"Request {rival} after the service budget."
        elif d["scores"][side]["state"] == "possible_blockage" or not a.detection.near:
            why = f"Request {rival} after a discharge gap on {side}."
        else:
            # A stalled front is not proof of sustained discharge.
            rival = action.side
            why = "No recent discharge. " + d["explanation"]
        proposal = Action.request(rival) if rival else Action.HOLD
        d.update(requested=proposal, explanation=(
            f"Congested. {why} Budget {budget:g} s, slack {slack:g} s."))
        return proposal
