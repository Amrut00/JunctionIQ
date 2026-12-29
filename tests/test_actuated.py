import json
from dataclasses import replace

import pytest
import traci.constants as tc

from benchmarks.actuated import comparison, differences, matched
from junctioniq.common.observations import DIRECTIONS, Detection, Signal
from junctioniq.controllers import Action, DetectorUnavailable
from junctioniq.controllers.actuated import VehicleActuated
from junctioniq.safety import Engine
from junctioniq.simulation.actuated import profile
from junctioniq.simulation.observations import Observer
from junctioniq.simulation.runner import Runner


def detector(distance=100):
    lengths = {f"{s}_in_{i}": 280 for s in DIRECTIONS for i in range(3)}
    return Observer(lengths, distance, 30, .1)


def vehicle(side, distance, speed=0, lane=1, length=5):
    return {tc.VAR_LANE_ID: f"{side}_in_{lane}", tc.VAR_LANEPOSITION: 280-distance,
            tc.VAR_SPEED: speed, tc.VAR_WAITING_TIME: 0, tc.VAR_LENGTH: length}


def lights(side="north", elapsed=10):
    colors = {s: "green" if s == side else "red" for s in DIRECTIONS}
    return Signal(f"{side}_green", side, colors, elapsed, elapsed, not side)


def test_passage_history_beyond_decision_cadence_and_privacy():
    obs = detector()
    for i in range(1, 21):
        rows = {"secret_id": vehicle("north", 105-i*5, 10, 2, 12),
                "invisible": vehicle("west", 101)}
        state = obs.sample(i/2, rows, lights(elapsed=i/2))
    a = state.approaches["north"]
    assert a.detection == Detection(1, 10, 6.5)
    assert a.lane_counts == (0, 0, 1) and a.speed_mps == 10
    assert not state.approaches["west"].vehicles
    assert "secret_id" not in state.to_json()
    assert set(json.loads(state.to_json())["approaches"]["north"]["detection"]) == {
        "near", "last_near_s", "last_passage_s"}
    gone = obs.sample(15, {"s": vehicle("south", 60)}, lights(elapsed=15))
    assert gone.approaches["north"].entries == 1
    assert VehicleActuated().decide(gone) == Action.REQUEST_SOUTH


@pytest.mark.parametrize("last,expected", [(6.5, Action.REQUEST_SOUTH), (7, Action.REQUEST_SOUTH),
                                           (7.5, Action.HOLD)])
def test_gap_boundary(last, expected):
    obs = detector()
    obs.sample(last, {"pass": vehicle("north", 40, 5)}, lights(elapsed=last))
    sample = obs.sample(10, {"far": vehicle("north", 95), "s": vehicle("south", 4)}, lights())
    policy = VehicleActuated()
    assert policy.decide(sample) == expected
    assert policy.decision["gap_s"] == 10-last
    if expected != Action.HOLD:
        assert policy.decision["skipped"] == ["east"]
    assert policy.decide(sample) == expected


def test_rest_skip_and_transition_arrivals():
    obs, policy = detector(), VehicleActuated()
    assert policy.decide(obs.sample(5, {}, lights(elapsed=5))) == Action.HOLD
    assert policy.decision["reason"] == "NO_DEMAND"
    cars = {"n": vehicle("north", 55)}
    assert policy.decide(obs.sample(10, cars, lights())) == Action.HOLD
    assert policy.decision["reason"] == "REST_IN_GREEN"
    cars["s"] = vehicle("south", 70)
    assert policy.decide(obs.sample(15, cars, lights(elapsed=15))) == Action.REQUEST_SOUTH
    cars["w"] = vehicle("west", 9)
    assert policy.decide(obs.sample(20, cars, lights(None, 0))) == Action.HOLD
    assert policy.decide(obs.sample(25, cars, lights("south", 1))) == Action.HOLD
    assert policy.decision["reason"] == "MIN_GREEN_PENDING"
    assert policy.decide(obs.sample(35, cars, lights("south", 11))) == Action.REQUEST_WEST


def test_stopping_moving_and_long_vehicle_presence():
    obs, policy = detector(), VehicleActuated()
    for t, speed in [(5, 0), (10, .2), (15, 0), (20, .1)]:
        cars = {"bus": vehicle("north", 14, speed, 2, 12), "e": vehicle("east", 80)}
        assert policy.decide(obs.sample(t, cars, lights(elapsed=t))) == Action.HOLD
    assert policy.decision["reason"] == "GREEN_EXTENSION"
    assert policy.decision["gap_s"] == 0


def test_saturated_detector_repeated_overrides_follow_executed_phase():
    e, obs = Engine(VehicleActuated(), capacity=50), detector()
    cars = {s: vehicle(s, 3, lane=2) for s in DIRECTIONS}
    for _ in range(900):
        green = e.side if e.stage == "green" else None
        sig = Signal(e.stage, green, e.colors, e.elapsed+.5, e.elapsed+.5 if green else 0, not green)
        event = e.tick(obs.sample(e.now+.5, cars, sig), True)
        if event and "policy" in event:
            assert event["policy"]["approach"] == green
            assert event["policy"]["requested"] == Action.HOLD
    assert e.counts["fairness"] >= 2
    assert e.service.maximum_red <= 90
    assert len(e.log) <= 50
    assert any(x["override"] and x["applied"] != Action.HOLD for x in e.log)


@pytest.mark.parametrize("gap", [0, -1, 2.1, float("nan"), float("inf")])
def test_bad_gap(gap):
    with pytest.raises(ValueError):
        VehicleActuated(gap)


def test_unavailable_inputs():
    policy = VehicleActuated()
    with pytest.raises(DetectorUnavailable):
        policy.decide(None)
    obs = detector().sample(10, {}, lights())
    a = obs.approaches["north"]
    for bad in (None, Detection(0, 12, None), Detection(0, None, float("nan")), Detection(1, 10, 10)):
        obs.approaches["north"] = replace(a, detection=bad)
        with pytest.raises(DetectorUnavailable):
            policy.decide(obs)
    e = Engine(policy)
    short = detector(25)
    for _ in range(10):
        e.tick(short.sample(e.now+.5, {}, lights(elapsed=e.now+.5)))
    assert e.log[-1]["fallback"] == "SENSOR_FAILURE"
    assert e.log[-1]["policy"]["reason"] == "DETECTOR_UNAVAILABLE"


def test_real_reset_and_policy_records():
    with Runner(network="extended", scenario="heavy", controller_factory=VehicleActuated,
                analytics=True) as r:
        r.step(150)
        first = r.control.engine
        log = r.analytics.records.report(r.analytics)["control"]["decisions"]
        assert any(x.get("policy", {}).get("reason") == "GAP_OUT" or x["override"] for x in log)
        json.dumps(log, allow_nan=False)
        r.reset(scenario="low")
        assert r.control.engine.controller is not first.controller
        assert not r.control.engine.log
        assert all(a.detection == Detection(0, None, None) for a in r.observation.approaches.values())


def test_matched_demand_and_zero_baseline():
    rows = matched(("isolated", 42, 90))
    totals = [r for r in rows if r["side"] == "total"]
    assert len(totals) == 3 and len({r["demand_sha256"] for r in rows}) == 1
    assert len({r["scheduled"] for r in totals}) == 1
    assert all(r["unaccounted"] == 0 for r in rows)
    summary = list(comparison(rows))
    assert all(r["actuated_delta"] == 0 for r in summary if r["metric"] == "scheduled")
    assert all(r["actuated_pct"] is None for r in summary if r["native"] == 0)
    for item in differences(rows):
        if item["native"] == 0:
            assert item["pct"] is None
        if item["delta"] is not None:
            assert item["measured"] - item["native"] == item["delta"]


def test_direction_reversal():
    _, routes = profile("reversal", 123, 900)
    assert {v[0].get("edges").split()[0] for v in routes} == {"north_in", "south_in"}
    for v in routes:
        assert v[0].get("edges").startswith("north" if float(v.get("depart")) < 450 else "south")
