from dataclasses import replace
import json

import pytest
import traci.constants as tc

from benchmarks.adaptive import VARIANTS, matched
from benchmarks.actuated import comparison, differences
from junctioniq.common.observations import DIRECTIONS, Signal
from junctioniq.controllers import Action, DetectorUnavailable
from junctioniq.controllers.adaptive import Adaptive, AdaptiveConfig, unit
from junctioniq.safety import Engine
from junctioniq.simulation.runner import Runner
from test_actuated import detector, lights, vehicle


@pytest.mark.parametrize("kwargs", [dict(pressure=1), dict(bias=-1), dict(saturation=True),
                                    dict(horizon_s=4), dict(productivity=float("nan"))])
def test_invalid_parameters(kwargs):
    with pytest.raises(ValueError):
        AdaptiveConfig(**kwargs)


def test_normalization_and_priority():
    assert [unit(v) for v in (-1, .5, 2)] == [0, .5, 1]
    cars = {str(i): vehicle("west", i+1, lane=2) for i in range(9)}
    cars["north"] = vehicle("north", 20)
    sample = detector().sample(10, cars, lights())
    policy = Adaptive()
    assert policy.decide(sample) == Action.REQUEST_WEST
    w = policy.decision["scores"]["west"]
    assert w["pressure"] == .75*.5+.25
    assert w["score"] == .55*w["pressure"]+.1*w["forecast"]
    assert w["urgency"] == 0
    assert Adaptive(VARIANTS["queue"]).decide(sample) == Action.REQUEST_WEST


def test_empty_single_ties_minimum_and_hysteresis():
    p, obs = Adaptive(), detector()
    assert p.decide(obs.sample(0, {}, lights(elapsed=0))) == Action.HOLD
    cars = {"opaque": vehicle("east", 60, 9), "other": vehicle("south", 60, 9)}
    assert p.decide(obs.sample(5, cars, lights(elapsed=5))) == Action.HOLD
    sample = obs.sample(10, cars, lights())
    assert p.decide(sample) == p.decide(sample) == Action.REQUEST_EAST
    assert p.decision["scores"]["east"]["forecast"] > 0
    assert "opaque" not in sample.to_json()+json.dumps(p.decision)
    assert p.decide(obs.sample(15, cars, lights(None, 0))) == Action.HOLD
    assert p.decide(obs.sample(20, {"n": vehicle("north", 3)}, lights())) == Action.HOLD
    cars = {"n": vehicle("north", 2), "s": vehicle("south", 4), "s2": vehicle("south", 8)}
    sample = detector().sample(10, cars, lights())
    assert Adaptive(VARIANTS["delay"]).decide(sample) == Action.REQUEST_SOUTH
    assert Adaptive(VARIANTS["bias"]).decide(sample) == Action.HOLD


def test_recovery_protects_moving_platoon_but_yields_to_deadline():
    obs = detector()
    cars = {str(i): vehicle("south", i+1, lane=2) for i in range(15)}
    cars["n"] = vehicle("north", 12, 6)
    sample = obs.sample(10, cars, lights())
    p = Adaptive()
    assert Adaptive(AdaptiveConfig(recovery_cycles=0)).decide(sample) == Action.REQUEST_SOUTH
    assert p.decide(sample) == Action.HOLD
    assert p.decision["penalty"] == 1
    assert p.decide(obs.sample(20, cars, lights(elapsed=20))) == Action.REQUEST_SOUTH
    assert p.decide(obs.sample(90, cars, lights(elapsed=10))) == Action.REQUEST_SOUTH


def test_discharge_requires_positive_crossing_and_expires():
    obs, p = detector(), Adaptive()
    cars = {"bus": vehicle("north", 4, 0, 2, 12), "truck": vehicle("north", 12, 0, 2, 10)}
    for i in range(41):
        sample = obs.sample(i/2, cars, lights(elapsed=i/2))
        p.decide(sample)
        if i == 10:
            assert p.decision["scores"]["north"]["state"] == "startup"
    n = p.decision["scores"]["north"]
    assert n["state"] == "possible_blockage" and n["discharges"] == 0
    # Disappearance and movement within the same approach do not count.
    cars = {"bus": vehicle("north", 1, 2, 2, 12)}
    assert obs.sample(20.5, cars, lights()).approaches["north"].flow.discharges == 0
    cars["bus"][tc.VAR_LANE_ID] = ":center_0_0"
    cars["new"] = vehicle("north", 4)
    sample = obs.sample(21, cars, lights())
    p.decide(sample)
    n = p.decision["scores"]["north"]
    assert n["state"] == "flowing" and n["discharge_vps"] == .1 and n["idle_s"] == 0
    assert obs.sample(21.5, cars, lights()).approaches["north"].flow.discharges == 1
    f = obs.sample(31, cars, lights()).approaches["north"].flow
    assert f.discharges == 0 and f.last_discharge_s == 21 and f.productive_s == 0


def test_coverage_growth_and_deadlines_survive_creeping():
    p, obs = Adaptive(), detector()
    cars = {"e": vehicle("east", 98), "w": vehicle("west", 103)}
    for i in range(161):
        if i == 150:
            cars["w"] = vehicle("west", 3)
        if i == 160:
            cars["e"] = vehicle("east", 95, .3)
        sample = obs.sample(i/2, cars, lights(elapsed=i/2))
        if i == 159:
            f = sample.approaches["east"].flow
            assert f.saturated and f.saturated_s == 79.5
    assert sample.approaches["west"].flow.growth_vps == .1
    assert p.decide(sample) == Action.REQUEST_EAST
    east = p.decision["scores"]["east"]
    assert east["queue"] == 0 and east["urgency"] == 80/90 and east["remaining_s"] == 10


def test_sensor_outage():
    p = Adaptive()
    for value in (None, detector().sample(10, {}, lights())):
        if value:
            a = value.approaches["east"]
            value.approaches["east"] = replace(a, flow=replace(a.flow, growth_vps=float("inf")))
        with pytest.raises(DetectorUnavailable):
            p.decide(value)
    e, obs = Engine(p), detector(20)
    for _ in range(10):
        e.tick(obs.sample(e.now+.5, {}, lights(elapsed=e.now+.5)))
    assert e.log[-1]["fallback"] == "SENSOR_FAILURE"


@pytest.mark.parametrize("stall", [False, True])
def test_sustained_competition_supervisor_and_extended_clearance(stall):
    e, obs = Engine(Adaptive(), capacity=60), detector()
    cars = {s: vehicle(s, 95, lane=2) for s in DIRECTIONS}
    for _ in range(800):
        green = e.side if e.stage == "green" else None
        sig = Signal(e.stage, green, e.colors, e.elapsed+.5, e.elapsed+.5 if green else 0, not green)
        clear = not (stall and e.stage == "all_red" and e.now < 60)
        event = e.tick(obs.sample(e.now+.5, cars, sig), clear)
        if event and "policy" in event:
            assert event["policy"]["approach"] == green
            if not green:
                assert event["policy"]["requested"] == Action.HOLD
    assert not any(h.avoidable for h in e.service.history.values())
    assert sum(h.unavoidable for h in e.service.history.values()) == int(stall)
    if stall:
        assert e.extra_s == .5 and e.service.maximum_red == 90.5
    else:
        assert e.extra_s == 0 and e.service.maximum_red <= 90
    assert all(h.services >= 2 for h in e.service.history.values())
    assert e.counts["safety"] + e.counts["fairness"] > 0
    assert len(e.log) == 60


def test_reset_and_real_discharge():
    with Runner(network="extended", scenario="heavy", controller_factory=Adaptive) as r:
        old = r.control.engine.controller
        r.step(180)
        assert any(a.flow.last_discharge_s is not None for a in r.observation.approaches.values())
        json.dumps(list(r.control.engine.log), allow_nan=False)
        r.reset(scenario="low")
        assert r.control.engine.controller is not old
        assert all(a.flow.last_discharge_s is None for a in r.observation.approaches.values())


def test_extended_comparison():
    rows = matched(("balanced", 42, 40))
    assert len(rows) == 40 and len({r["demand_sha256"] for r in rows}) == 1
    assert all(r["delta"] == 0 for r in differences(rows, "actuated") if r["metric"] == "scheduled")
    summary = list(comparison(rows, ("actuated", "adaptive")))
    assert all(r["adaptive_delta"] == 0 for r in summary if r["metric"] == "scheduled")
