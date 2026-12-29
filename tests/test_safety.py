"""Boundary tests require neither SUMO nor a TraCI client."""
from dataclasses import replace
from random import Random

import pytest

from junctioniq.common.observations import Approach, DIRECTIONS, Observation, Signal
from junctioniq.controllers import Action
from junctioniq.safety import Engine, Timing


class Script:
    name = "test"

    def __init__(self, action=Action.HOLD):
        self.action = action

    def decide(self, observation):
        if self.action == "raise":
            raise ValueError("intentionally broken")
        return self.action


def sample(e, demand=DIRECTIONS, stopped=True):
    values = {}
    for s in DIRECTIONS:
        n = int(s in demand)
        q = n if stopped else 0
        values[s] = Approach(n, q, q, 5*q, n-q, q, q, 0, 0, (n, 0, 0), (q, 0, 0))
    green = e.side if e.stage == "green" else None
    t = e.elapsed + .5
    return Observation(e.now+.5, "test", True, (), values,
                       Signal(e.stage, green, e.colors, t, t if green else 0, not green))


def run(e, seconds, demand=DIRECTIONS, clear=True):
    for _ in range(int(seconds*2)):
        e.tick(sample(e, demand), clear)


@pytest.mark.parametrize("kwargs", [dict(step=1), dict(interval=0), dict(clearance=5.5),
                                     dict(yellow=2.5), dict(minimum=46), dict(target=62.5),
                                     dict(maximum=20.1), dict(timeout=float("nan"))])
def test_configuration(kwargs):
    with pytest.raises(ValueError):
        Timing(**kwargs)


def test_exact_interlocks_and_legal_mask():
    e = Engine(Script(Action.REQUEST_EAST))
    run(e, 5)
    assert e.log[-1]["reason"] == "MIN_GREEN_ACTIVE"
    assert not e.log[-1]["legal"][Action.REQUEST_EAST]
    run(e, 4.5)
    assert e.elapsed == 9.5 and e.stage == "green"
    run(e, .5)
    assert e.stage == "yellow" and e.log[-1]["accepted"]
    assert e.next == "east"
    run(e, 2.5)
    assert e.stage == "yellow"
    run(e, .5)
    assert e.stage == "all_red"
    run(e, 5.5)
    assert not any(c != "red" for c in e.colors.values())
    run(e, .5)
    assert e.stage == "green" and e.side == "east"
    run(e, 10)
    assert e.elapsed == 10 and e.service.history["east"].services == 1
    assert e.service.history["north"].green_s == 10


@pytest.mark.parametrize("clear", [False, None])
def test_never_release_on_timeout(clear):
    e = Engine(Script(Action.REQUEST_WEST), Timing(timeout=2))
    run(e, 19, clear=clear)
    assert e.stage == "waiting"
    assert e.log[-1]["reason"] == ("JUNCTION_OCCUPIED" if clear is False else "CLEARANCE_UNKNOWN")
    run(e, 2, clear=clear)
    assert e.extra_s == 2 and e.fault == "CLEARANCE_TIMEOUT"
    assert set(e.colors.values()) == {"red"}
    with pytest.raises(RuntimeError):
        run(e, .5)


def test_extra_clearance_and_target_violation():
    e = Engine(Script(), Timing(timeout=70))
    run(e, 93, clear=False)
    assert e.stage == "waiting"
    run(e, .5)
    assert e.stage == "green" and e.extra_s > 0
    assert sum(s.unavoidable for s in e.service.history.values()) == 3
    assert not any(s.avoidable for s in e.service.history.values())


def test_rest_and_disappearing_competition():
    e = Engine(Script(Action.REQUEST_SOUTH))
    run(e, 60, ())
    run(e, 10, ["north"])
    assert e.elapsed == 70 and not e.transitions
    run(e, .5, ["west"])
    assert e.next == "west" and e.log[-1]["reason"] == "MAX_GREEN_REACHED"
    run(e, 3, ())
    run(e, 6, ["east"])
    assert e.side == "east"
    run(e, 9.5, ["south"])
    run(e, .5, ())
    assert e.stage == "green" and e.elapsed == 10


@pytest.mark.parametrize("action", [None, 99, "unknown", float("nan"), "raise"])
def test_bad_policy_fallback(action):
    e = Engine(Script(action))
    run(e, 20)
    assert e.stage == "yellow" and e.next == "east"
    assert e.counts["fallbacks"] == 4
    assert e.log[-1]["reason"] == ("CONTROLLER_ERROR" if action == "raise" else "INVALID_ACTION")
    run(e, 9)
    assert e.side == "east" and e.stage == "green"


def test_sensor_failures_and_brief_motion():
    e = Engine(Script())
    run(e, 12)
    e.tick(sample(e, stopped=False))
    h = e.service.history["west"]
    assert h.demand_red_s == h.demand_s == 12
    for obs in [None, replace(sample(e), time_s=0), replace(sample(e), valid=False)]:
        assert e.tick(obs)["reason"] == "SENSOR_FAILURE"
    obs = sample(e)
    obs.approaches["east"] = replace(obs.approaches["east"], speed_mps=float("inf"))
    assert e.tick(obs)["reason"] == "SENSOR_FAILURE"
    run(e, .5)
    assert e.tick(sample(e), proposal=Action.REQUEST_EAST)["reason"] == "RATE_LIMIT"


@pytest.mark.parametrize("action", [Action.REQUEST_NORTH, Action.HOLD])
@pytest.mark.parametrize("target", [63, 90])
def test_starvation_and_quantization(action, target):
    e = Engine(Script(action), Timing(interval=7.5, target=target))
    run(e, 900)
    assert e.service.maximum_red <= target
    assert min(h.services for h in e.service.history.values()) >= 8
    assert e.counts["fairness"] > 0
    assert any(t["time_s"] % 7.5 for t in e.transitions if t["stage"] == "yellow")


def test_reproducible_randomized_adversary():
    def replay():
        rng = Random(87)
        e = Engine(Script(), capacity=80)
        for i in range(6000):
            old, age = e.stage, e.elapsed
            demand = DIRECTIONS if i < 3000 else [s for s in DIRECTIONS if rng.random() < .8]
            result = e.tick(sample(e, demand), True, rng.choice([*Action, None]))
            assert sum(c == "green" for c in e.colors.values()) <= 1
            if e.stage == old:
                assert e.elapsed == age+.5
            else:
                required, successor = {"green": (10, "yellow"), "yellow": (3, "all_red"),
                                       "all_red": (6, "green")}[old]
                assert age+.5 >= required and successor == e.stage
                assert result and e.elapsed == 0
        assert len(e.log) == len(e.transitions) == 80
        assert e.service.maximum_red <= 90
        return e.log, e.transitions, e.counts
    assert replay() == replay()


def test_distinguish_locked_deadlines_from_a_missed_reservation():
    e = Engine(Script())
    run(e, 1)
    h = e.service.history
    h["east"].demand_red_s = h["south"].demand_red_s = 80
    e.service.blocked("north")
    assert h["south"].conflict == "SIMULTANEOUS_CLEARANCE_DEADLINES"
    # Inject a planner defect without any clearance delays for West.
    h["west"].demand_red_s = 90
    run(e, .5)
    assert h["west"].avoidable == 1
    assert e.log[-1]["violations"] == [("west", "MISSED_RESERVATION")]
