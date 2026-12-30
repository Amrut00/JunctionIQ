from dataclasses import replace

import pytest
import traci.constants as tc

from benchmarks.saturation import Probe
from junctioniq.common.observations import DIRECTIONS, Signal
from junctioniq.controllers import Action, DetectorUnavailable
from junctioniq.controllers.saturation import SaturationAware
from junctioniq.safety import Engine, Timing
from junctioniq.simulation.runner import Runner
from test_actuated import detector, lights, vehicle


def traffic(sides=DIRECTIONS, count=5):
    return {f"{s}{i}": vehicle(s, 3+7*i, lane=2) for s in sides for i in range(count)}


def test_conditions_and_release_hysteresis():
    p, obs = SaturationAware(), detector()
    assert p.observe(obs.sample(0, {}, lights(elapsed=0))) == "low"
    assert p.observe(obs.sample(1, traffic(["north"]), lights(elapsed=1))) == "concentrated"
    assert p.observe(obs.sample(2, traffic(["east", "west"], 3), lights(elapsed=2))) == "moderate"
    assert p.observe(obs.sample(5, traffic(), lights(elapsed=5))) == "congested"
    assert p.observe(obs.sample(20, {}, lights(elapsed=20))) == "congested"
    assert p.observe(obs.sample(21, {}, lights(elapsed=21))) == "low"
    assert SaturationAware(lane=False).observe(detector().sample(5, traffic(), lights())) == "moderate"


def test_crossing_lane_boundary_and_information_isolation():
    obs = detector()
    rows = {"private_id": vehicle("west", 4, lane=2), "edge": vehicle("north", 92, lane=1)}
    before = obs.sample(1, rows, lights(elapsed=1))
    assert before.approaches["north"].lane_saturated == (False, True, False)
    rows["private_id"][tc.VAR_LANE_ID] = ":center_1_0"
    after = obs.sample(1.5, rows, lights(elapsed=1.5))
    assert after.approaches["west"].lane_discharges == (0, 0, 1)
    assert "private_id" not in after.to_json()
    assert obs.sample(11.5, rows, lights()).approaches["west"].lane_discharges == (0, 0, 0)


def flowing(elapsed, slack=9, lane=1):
    sample = detector().sample(100, traffic(), lights(elapsed=elapsed))
    for s, a in sample.approaches.items():
        age = 81-slack if s == "east" else 0
        flow = replace(a.flow, discharges=3,
                       last_discharge_s=99, productive_s=4 if s == "north" else 0,
                       demand_s=age, since_service_s=age, red_demand_s=age)
        sample.approaches[s] = replace(a, flow=flow, lane_discharges=tuple(3*int(i == lane) for i in range(3)))
    return sample


def test_productive_budget_and_deadline_priority():
    p = SaturationAware()
    assert p.decide(flowing(11)) == Action.HOLD
    assert p.decide(flowing(18)) == Action.HOLD
    assert p.decide(flowing(19)) == Action.REQUEST_EAST
    assert p.decide(flowing(19, lane=2)) == Action.HOLD
    assert p.decision["budget_s"] == 21
    assert p.decide(flowing(21, lane=2)) == Action.REQUEST_EAST
    assert p.decide(flowing(11, slack=.5)) == Action.REQUEST_EAST
    assert p.decide(flowing(9, slack=.5)) == Action.HOLD


def test_residual_follows_observed_service():
    p, obs = SaturationAware(), detector()
    for t in (10, 50):
        p.decide(obs.sample(t, traffic(), lights()))
        assert p.decide(obs.sample(t+1, traffic(), lights(None, 0))) == Action.HOLD
    assert p.residual["north"] == [0, 0, 2]
    p.observe(obs.sample(52, {}, lights(None, 0)))
    assert p.residual["north"] == [0, 0, 0]


def test_invalid_lane_information():
    sample = flowing(11)
    a = sample.approaches["east"]
    for bad in [(), (0, 0, 0), (-1, 2, 2), (1.5, 1.5, 0)]:
        sample.approaches["east"] = replace(a, lane_discharges=bad)
        with pytest.raises(DetectorUnavailable):
            SaturationAware().decide(sample)


def test_deterministic_continuous_competition():
    def execute():
        e, obs = Engine(SaturationAware(), Timing(interval=1)), detector()
        for _ in range(700):
            green = e.side if e.stage == "green" else None
            sig = Signal(e.stage, green, e.colors, e.elapsed+.5, e.elapsed+.5 if green else 0, not green)
            e.tick(obs.sample(e.now+.5, traffic(), sig), True)
        assert e.service.maximum_red <= 90
        assert all(h.services >= 2 and not h.avoidable for h in e.service.history.values())
        assert all(x["duration_s"] >= dict(green=10, yellow=3, all_red=6)[x["previous"]]
                   for x in e.transitions)
        return list(e.log)
    assert execute() == execute()


def test_relative_proposals_and_real_reset():
    p = Probe("relative")
    assert p.decide(flowing(11)) == Action.HOLD and p.decision is None
    p.decide(flowing(15))
    assert p.decision["elapsed_s"] == 15
    with Runner(scenario="heavy", network="extended", controller_factory=SaturationAware,
                timing=Timing(interval=1)) as r:
        r.step(160)
        old = r.control.engine.controller
        assert r.control.engine.counts["calls"] == 80
        assert not r.control.engine.counts["fallbacks"]
        r.reset()
        new = r.control.engine.controller
        assert old is not new and not new.congested and new.current is None
        assert all(x == [0]*3 for x in new.residual.values())
