from dataclasses import replace
from types import SimpleNamespace

import gymnasium as gym
from gymnasium.utils.env_checker import check_env
import numpy as np
import pytest

from junctioniq.environment import ACTIONS, JunctionEnv, Reward
from junctioniq.environment.features import Encoder, NAMES
from junctioniq.environment.reward import Ledger
from junctioniq.safety import Engine, Timing
from test_actuated import detector, lights, vehicle
from test_safety import Script, sample


def test_checker():
    with JunctionEnv() as env:
        check_env(env, skip_render_check=True)


def test_sensor_order_missing_clipping_privacy():
    state = detector().sample(10, {"secret": vehicle("north", 1, lane=2)}, lights())
    encoder = Encoder()
    x = encoder.encode(state)
    assert x.dtype == np.float32 and x.shape == (95,)
    assert NAMES[0] == "north.count0" and NAMES[83] == "west.available"
    assert NAMES[84] == "green_north" and NAMES[-1] == "mandatory"
    assert x[2] == x[5] == np.float32(.05) and x[20] == x[84] == 1
    assert np.all(encoder.encode(replace(state, missing=("north",)))[:21] == 0)
    a = state.approaches["north"]
    for bad in (replace(a, flow=None), replace(a, detection=None), replace(a, rate_vph=np.nan)):
        state.approaches["north"] = bad
        assert not encoder.encode(state)[:21].any()
    state.approaches["north"] = replace(a, speed_mps=99)
    assert encoder.encode(state)[7] == 1 and encoder.clipped[7] == 1
    other = detector().sample(10, {"different": vehicle("north", 1, lane=2),
                                    "hidden": vehicle("west", 150)}, lights())
    np.testing.assert_array_equal(encoder.encode(other), x)


def test_delay_conservation():
    ledger = Ledger(Reward(scale=1))
    m = SimpleNamespace(schedule={"a": 0}, wait={}, delay={}, pending=set(), time=0.)
    obs = detector().sample(0, {}, lights())
    def charge(expected):
        m.time += .5
        before = ledger.balances()
        ledger.sample(m, obs, .5)
        assert ledger.cost(before)[0] == -expected

    m.pending.add("a")
    charge(.5)
    charge(.5)
    m.pending.clear()
    m.delay["a"] = 1
    m.wait["a"] = 0
    charge(0)
    m.wait["a"] = .5
    charge(.5)
    charge(0)
    m.wait.update(a=1, b=.5)
    charge(1)
    charge(0)
    assert ledger.balances() == (1.5, 1, 0)
    with pytest.raises(ValueError):
        Reward(scale=float("nan"))
    m.wait["a"] = float("inf")
    with pytest.raises(ValueError):
        charge(0)


def test_observed_only():
    ledger = Ledger(Reward(scale=1, observed_only=True))
    m = SimpleNamespace(schedule={}, wait={}, delay={}, pending=set(), time=0.)
    d = detector()
    for rows, expected in [({}, 0), ({"a": vehicle("west", 3, 7)}, 0),
                           ({"a": vehicle("west", 2)}, .5),
                           ({"a": vehicle("west", 2), "b": vehicle("east", 3)}, 1), ({}, 0)]:
        m.time += .5
        before = ledger.balances()
        ledger.sample(m, d.sample(m.time, rows, lights()), .5)
        assert ledger.cost(before)[0] == -expected


@pytest.mark.parametrize("interval", [.5, 1])
def test_mapping_and_preview_match_actual_supervisor(interval):
    assert [a.side for a in ACTIONS] == [None, "north", "east", "south", "west"]
    e = Engine(Script(), Timing(interval=interval))
    forced = False
    for _ in range(600):
        obs = sample(e)
        if e.stage == "green" and obs.time_s % interval == 0:
            count = e.counts.copy()
            mask = e.legal_green(obs)
            assert mask and e.counts == count and e.now == obs.time_s-.5
            event = e.tick(obs, True)
            assert mask == tuple(a for a in ACTIONS if event["legal"][a] and a.side != event["approach"])
            if not event["legal"][ACTIONS[0]]:
                assert event["override"]
                forced = True
        else:
            event = e.tick(obs, True)
            if event and event["override"]:
                assert event["execution"] == "SERVICE_DEADLINE_RISK"
    assert forced == (interval == .5)
    assert e.counts["fairness"] > 0


def test_immediate_request_extended_clearance_and_cleanup(monkeypatch):
    from junctioniq.simulation import controlled
    original = controlled.clearance
    delayed = []
    def extend(*args):
        if len(delayed) < 3:
            delayed.append(True)
            return False
        return original(*args)
    monkeypatch.setattr(controlled, "clearance", extend)
    with JunctionEnv() as env:
        _, info = env.reset(seed=42, options=dict(scenario="heavy", duration=120))
        assert list(info["action_mask"]) == [1, 0, 0, 0, 0]
        _, _, _, _, info = env.step(4)
        assert info["elapsed_s"] == 10 and not info["valid"]
        while not info["action_mask"][1:].any():
            _, _, _, _, info = env.step(0)
        r = env.runner
        with pytest.raises(RuntimeError):
            r.step()
        t = r.time
        action = int(np.flatnonzero(info["action_mask"][1:])[0]+1)
        _, _, _, _, info = env.step(action)
        assert info["executed"] == action and info["valid"]
        e = r.control.engine
        assert e.transitions[0]["time_s"] == t and e.transitions[0]["stage"] == "yellow"
        assert info["elapsed_s"] >= 20.5 and e.extra_s >= 1.5
        assert sum(env.ledger.balances()[:2]) == r.metrics.summary()["inclusive_delay_s"]
    assert r.proc.poll() == 0


def test_seeds_independence_and_reset():
    with JunctionEnv(interval=3) as a, JunctionEnv(interval=3) as b:
        for env in (a, b):
            env.reset(seed=123, options=dict(scenario="heavy"))
        old = a.runner.proc
        assert old.pid != b.runner.proc.pid
        x = a.step(0)
        assert x[4]["time_s"] == 12 and b.runner.time == 0
        np.testing.assert_array_equal(x[0], b.step(0)[0])
        a.reset(seed=123, options=dict(scenario="heavy"))
        assert old.poll() == 0 and a.ledger.balances() == (0, 0, 0)
        assert a.encoder.samples == 1 and a.runner.control.engine.now == 0
        np.testing.assert_array_equal(x[0], a.step(0)[0])
        with pytest.raises(ValueError):
            a.step(-1)


@pytest.mark.parametrize("finish", [False, True])
def test_end_semantics(finish):
    with JunctionEnv() as env:
        env.reset(seed=42, options=dict(scenario="low", duration=.5, finish_on_empty=finish))
        _, reward, done, limit, info = env.step(0)
        assert done == finish and limit != finish and info["bootstrap"] == limit
        assert not info["discard"] and info["elapsed_s"] == .5 and reward == 0
        assert not env.runner.conn
        with pytest.raises(gym.error.ResetNeeded):
            env.step(0)


@pytest.mark.parametrize("fault", [False, True])
def test_abort_discard_and_cleanup(monkeypatch, fault):
    with JunctionEnv() as env:
        env.reset(seed=42)
        r = env.runner
        def fail():
            if fault:
                r.control.engine.fail("SIGNAL_MISMATCH")
                raise RuntimeError("SIGNAL_MISMATCH")
            raise OSError("transport")
        monkeypatch.setattr(r.conn, "simulationStep", fail)
        _, _, _, truncated, info = env.step(0)
        assert truncated and info["discard"] and not info["bootstrap"]
        assert info["reason"] == ("SIGNAL_MISMATCH" if fault else "SUMO_FAILURE")
        assert r.proc.poll() == 0


def test_random_legal_reconciles_unfinished_and_overrides():
    with JunctionEnv() as env:
        env.action_space.seed(123)
        for random in (True, False):
            _, info = env.reset(seed=42, options=dict(scenario="heavy", duration=240))
            total = 0
            override = False
            while True:
                act = env.action_space.sample(mask=info["action_mask"]) if random else 0
                x, reward, done, limit, info = env.step(act)
                assert env.observation_space.contains(x) and reward <= 0
                assert not info["discard"] and (info["valid"] or not random)
                override |= info["intervention"]
                total -= reward*100
                if done or limit:
                    break
            m = env.runner.metrics.summary()
            assert total == pytest.approx(m["inclusive_delay_s"]) and m["unfinished"]
            assert not m["collisions"] and not m["teleports"] and not env.runner.control.uncleared
            assert random or override
