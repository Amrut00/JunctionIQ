from unittest.mock import Mock

import numpy as np
import pytest
import torch

from benchmarks.qualification import Independent, screen
from benchmarks.qualification_report import LIMITS, gates, interval
from test_actuated import detector, lights, vehicle
from training.imitation import Student
from training.student import StudentPolicy


def test_no_clock_or_teacher_and_no_post_action_inputs():
    net = Student("B").eval()
    sensor = detector()
    state = sensor.sample(11, {"one": vehicle("east", 3)}, lights(elapsed=11))
    scheduled, independent = StudentPolicy(net), Independent(net)
    legal = np.array([True, False, True, False, False])
    scheduled.observe(state)
    assert scheduled.propose(legal) == (0, "scheduled")
    independent.history.update = Mock(side_effect=AssertionError("Schedule dependency"))
    independent.observe(state)
    assert independent.vector.shape == (95,)
    np.testing.assert_array_equal(independent.vector, scheduled.vector[:95])
    with torch.no_grad():
        net.action.bias[1] = 100
    assert independent.propose(legal) == (2, "review")
    assert independent.propose(np.array([True, False, False, False, False])) == (0, "single")
    assert len(independent.latencies) == 1
    independent.observe(sensor.sample(11.5, {}, lights(None)))
    assert independent.vector is None
    independent.observe(sensor.sample(12, {}, lights(None)))
    assert independent.vector is None
    independent.observe(sensor.sample(13, {}, lights(elapsed=2)))
    assert independent.vector is None


def test_service_and_neural_hold():
    net = Student("B").eval()
    with torch.no_grad():
        net.action.bias[0] = 100
    policy = Independent(net)
    policy.observe(detector().sample(12, {}, lights(elapsed=12)))
    assert policy.propose(np.array([True, False, True, True, False])) == (0, "review")
    choice, kind = policy.propose(np.array([False, False, True, True, False]))
    assert choice in (2, 3) and kind == "mandatory"


def test_clustered_pairs_and_qualification_limits():
    cells = np.repeat(np.arange(10.)[:, None], 10, axis=1)
    assert interval(cells-cells) == [0., 0.]
    assert interval(cells)[1]-interval(cells)[0] > 3
    baseline = dict.fromkeys(LIMITS, 0.)
    baseline.update(mean_inclusive_s=50., throughput_vph=1000.)
    better = dict(baseline, mean_inclusive_s=49.5, throughput_vph=995.)
    assert all(gates(baseline, better, -.01, -.01).values())
    for m, cap in LIMITS.items():
        assert not gates(baseline, dict(better, **{m: cap+.01}), -.01, -.01)[m]
    assert not gates(baseline, better, 0., -1.)["confidence"]
    assert not gates(baseline, better, -.1, 0.)["locked_delay"]
    assert not gates(baseline, dict(better, mean_inclusive_s=49.51), -.1, -1.)["delay"]


@pytest.mark.parametrize("name,data", [("a.json", '{"runs":[{"seed":20021}]}'),
                                      ("a.csv", "seed,name\n20029,heavy\n")])
def test_seed_collision(name, data):
    from tempfile import TemporaryDirectory
    from pathlib import Path
    with TemporaryDirectory() as directory:
        folder = Path(directory)
        (folder/name).write_text(data)
        with pytest.raises(ValueError):
            screen(folder)
