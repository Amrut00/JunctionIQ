from dataclasses import replace
from types import SimpleNamespace

import numpy as np
import pytest

pytest.importorskip("torch")

from benchmarks.refinement import disagreement, perturb, proposal, state_hash, window
from benchmarks.refinement_stats import (DELAY, FAIR, FAMILIES, PRIMARY, SEEDS, WORST,
                                         distribution, paired, select)
from junctioniq.environment import ACTIONS
from training.aggregation import eligible, plan
from training.refinement import check_examples
from training.student import StudentPolicy
from test_actuated import detector, lights, vehicle


def test_aggregation_allocation():
    excluded = set(range(10000, 10400)) | set(SEEDS)
    jobs = plan(excluded)
    assert jobs == plan(excluded) and len(jobs) == 200
    assert len({s for _, s, _ in jobs}) == 200
    assert all(10000 <= s < 20000 and s not in excluded for _, s, _ in jobs)
    assert all(len({arm for n, _, arm in jobs if n == name}) == 4 for name in PRIMARY)


def test_alignment_agreement_and_disagreement():
    event = dict(accepted=True, override=None, fallback=None, requested="HOLD", applied=ACTIONS[0])
    mask = np.array([True, False, True, True, False])
    assert eligible(event, mask, 0, 0, True)
    assert eligible(event, mask, 0, 2, True)
    for change in (dict(override="safety"), dict(accepted=False), dict(applied=ACTIONS[3]),
                   dict(requested="REQUEST_EAST"), dict(fallback="SENSOR_FAILURE")):
        assert not eligible(dict(event, **change), mask, 0, 2, True)
    assert not eligible(event, mask, 0, 1, True)
    assert not eligible(event, mask, 0, 2, False)


def test_aggregation_integrity():
    d = dict(x=np.zeros((2, 177), np.float32), mask=np.ones((2, 5), bool),
             student=np.array([0, 1]), y=np.array([2, 1]), time=np.array([10, 15]), episode=np.zeros(2))
    check_examples(d, 2)
    for change in (dict(time=np.array([10, 10])), dict(y=np.array([2, 5])),
                   dict(mask=np.zeros((2, 5), bool)), dict(x=np.full((2, 177), np.nan, np.float32))):
        with pytest.raises(ValueError):
            check_examples(dict(d, **change), 2)


def test_wrapper_and_sensor_isolation():
    obs = detector().sample(11, {"x": vehicle("east", 2, speed=3)}, lights(elapsed=11))
    student = StudentPolicy(None)
    student.observe(obs)
    mask = np.array([True, False, True, False, False])
    assert proposal(student, mask, obs, "queue") == (0, "scheduled")
    student.review = True
    assert proposal(student, mask, obs, "queue") == (2, "review")
    assert proposal(student, mask, obs, "legal") == (0, "review")
    noisy = perturb(obs, "noise")
    assert noisy == perturb(obs, "noise") and noisy.signal is obs.signal
    assert noisy.approaches["east"].speed_mps != obs.approaches["east"].speed_mps
    assert obs.valid and not perturb(replace(obs, time_s=180), "gap").valid
    assert perturb(replace(obs, time_s=183), "gap").valid
    e = SimpleNamespace(transitions=[])
    digest = state_hash(student, mask, e)
    e.transitions.append(dict(time_s=6))
    assert digest != state_hash(student, mask, e)


def test_counterfactual_categories_and_window():
    assert [disagreement(a, b, r) for a, b, r in
            [(0, 1, False), (0, 1, True), (1, 0, False), (2, 3, False), (3, 3, False)]] == [
        "miss", "repeat", "extra", "destination", "agreement"]
    before = dict(cost=10, crossed=2, queue=50, fair=1, sides=[dict(stopped_vehicle_s=10)])
    after = dict(cost=30, crossed=4, queue=170, fair=1, due=10,
                 sides=[dict(stopped_vehicle_s=25, due=5)])
    assert window(before, after) == dict(delay=2, throughput=60, queue=1, worst_wait=3, fairness=0)


def test_bootstrap_respects_common_seed_and_simplicity():
    records = {(name, seed, arm): {DELAY: seed-20010, FAIR: 1., WORST: 10.}
               for name in PRIMARY for seed in SEEDS for family in FAMILIES.values() for arm in family}
    assert select(records)[0] == "B"
    changes = paired(records, "3.1-C", DELAY, "V5")
    assert distribution(changes) == (0., 0., 0., 0., 0.)
    values = paired(records, "B", DELAY)
    assert distribution(values)[-2:] == distribution(values[:, :1])[-2:]
    with pytest.raises(ValueError):
        distribution(values[:9])


def test_student_drives_shadow_sees_executed_history(monkeypatch):
    from contextlib import nullcontext
    from xml.etree import ElementTree as ET

    from training import aggregation as agg

    class FakeRunner:
        def __init__(self, **kwargs):
            self.time = 0
            self.sensor = detector()
            self.control = SimpleNamespace(uncleared=0, engine=SimpleNamespace(
                fault=None, counts={"fallbacks": 0}, log=[], service=SimpleNamespace(history={})))
            self.metrics = SimpleNamespace(summary=lambda: dict(collisions=0, teleports=0, unaccounted=0))
            self.current = "north"

        def step(self, external):
            self.time += .5
            self.awaiting_action = self.time == 10
            return self.sensor.sample(self.time, {}, lights(self.current, self.time))

        def resume(self, action):
            assert self.time == 10 and action == ACTIONS[2]
            self.current = action.side
            self.control.engine.log.append(dict(time_s=self.time, accepted=True, fallback=None,
                override=None, requested=action.value, applied=action))

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

    class FakeStudent:
        def __init__(self, model):
            pass

        def observe(self, obs):
            self.vector = np.full(177, obs.time_s)

        def propose(self, mask):
            return 2, "review"

    monkeypatch.setattr(agg, "Runner", FakeRunner)
    monkeypatch.setattr(agg, "StudentPolicy", FakeStudent)
    monkeypatch.setattr(agg, "checkpoint", lambda key: (None, "hash"))
    monkeypatch.setattr(agg, "profile", lambda *args: ({}, ET.Element("routes")))
    monkeypatch.setattr(agg, "mask_for", lambda *args: np.array([True, False, True, False, False]))
    monkeypatch.setattr(agg.phase43, "startup_lock", nullcontext(), raising=False)
    for target in (0, 2):
        histories = []

        class Shadow:
            def __init__(self):
                self.decision = {}
                self.frames = []
                histories.append(self.frames)

            def decide(self, obs):
                self.frames.append((obs.time_s, obs.signal.green))
                return ACTIONS[target]

        monkeypatch.setattr(agg, "SaturationAware", Shadow)
        meta, rows = agg.collect(("low", 12000, "B-42"))
        assert len(histories) == 1 and len(histories[0]) == 900
        assert histories[0][9:11] == [(10, "north"), (11, "east")]
        assert len(rows) == 1 and rows[0][2:] == (2, target, 10)
        assert (rows[0][0] == 10).all() and meta["source"] == "B-42"
