from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import pytest
torch = pytest.importorskip("torch")
from torch.nn import functional as F

from junctioniq.controllers import Action
from junctioniq.controllers.saturation import SaturationAware
from junctioniq.environment.features import Encoder
from junctioniq.safety import Engine, Timing
from training.imitation import (SETTINGS, Student, dataset, load, objective, predictions, save,
                                score, weights)
from training.student import StudentPolicy
from test_actuated import detector, lights, vehicle


@pytest.mark.parametrize("variant,width", [("A", 95), ("B", 95), ("C", 177)])
def test_checkpoint_mask_and_inference(variant, width):
    with torch.random.fork_rng(), TemporaryDirectory() as directory:
        torch.manual_seed(42)
        model = Student(variant)
        x = torch.randn(3, width)
        mask = torch.tensor([[1, 0, 0, 0, 0], [0, 0, 1, 0, 1], [1, 0, 1, 0, 0]], dtype=torch.bool)
        with torch.no_grad():
            model.action.bias[0] = 100
        expected = model(x, mask)
        pred, dest = predictions(expected)
        assert pred.tolist() == [0, dest[1].item(), 0]
        assert pred[1] in (2, 4)
        path = Path(directory)/"test.pt"
        save(path, model, dict(SETTINGS, variant=variant), 1)
        restored = load(path)
        assert not restored.training
        for actual, original in zip(restored(x, mask), expected):
            assert torch.equal(actual, original)


def test_switch_only_destination_gradient():
    w = weights(torch.arange(5))
    logits = torch.zeros((3, 2), requires_grad=True)
    dest = torch.zeros((3, 4), requires_grad=True)
    y = torch.tensor([0, 1, 0])
    loss = objective((logits, dest), y, w)
    assert torch.allclose(loss, F.cross_entropy(logits, y, weight=w[1])+torch.log(torch.tensor(4.)))
    loss.backward()
    assert dest.grad[1].abs().sum() > 0 and not dest.grad[[0, 2]].any()
    dest.grad = None
    loss = objective((logits, dest), y*0, w)
    loss.backward()
    assert torch.isfinite(loss) and dest.grad is None


def test_decision_clock_and_isolation(monkeypatch):
    def forbidden(*args):
        raise AssertionError("Teacher consulted")

    monkeypatch.setattr(SaturationAware, "decide", forbidden)
    policy = StudentPolicy(Student("B"))
    sensor = detector()
    mask = np.array([True, False, True, True, False])
    obs = sensor.sample(11, {"id": vehicle("east", 2)}, lights(elapsed=11))
    policy.observe(obs)
    assert policy.vector.shape == (177,)
    np.testing.assert_array_equal(policy.vector[:95], Encoder().encode(obs))
    assert policy.propose(mask) == (0, "scheduled")
    assert policy.propose(np.array([False, False, True, False, False])) == (2, "single")
    choice, mode = policy.propose(np.array([False, False, True, True, False]))
    assert choice in (2, 3) and mode == "mandatory"
    policy.reset()
    assert policy.vector is None and not policy.latencies and policy.history.previous is None
    obs = sensor.sample(15, {"id": vehicle("east", 2)}, lights(elapsed=15))
    policy.observe(obs)
    assert policy.propose(mask)[1] == "review"
    policy.observe(replace(obs, missing=("north",)))
    assert policy.propose(mask) == (None, "fallback")


@pytest.mark.parametrize("variant", list("ABC"))
def test_supervised_intergreen(variant):
    policy = StudentPolicy(Student(variant))
    with torch.no_grad():
        policy.model.action.bias[2 if variant == "A" else 1] = 100
    engine = Engine(type("Dummy", (), {"name": "test"})(), Timing(interval=1))
    sensor = detector()
    for step in range(1, 39):
        now = step/2
        green = engine.side if engine.stage == "green" else None
        sig = replace(lights(green, engine.elapsed+.5), colors=engine.colors)
        obs = sensor.sample(now, {"one": vehicle("east", 2)}, sig)
        policy.observe(obs)
        action = Action.HOLD
        if green and now == 10:
            legal = engine.legal_green(obs)
            choice, mode = policy.propose(np.array([a in legal for a in Action]))
            assert mode == "review"
            action = tuple(Action)[choice]
        engine.tick(obs, True, action)
    assert [(t["time_s"], t["stage"]) for t in engine.transitions] == [
        (10, "yellow"), (13, "all_red"), (19, "green")]
    assert engine.side == "east"


def test_reject_wrong_split_size(monkeypatch):
    monkeypatch.setattr("training.imitation.Demonstrations", lambda *args: [])
    with pytest.raises(ValueError, match="Unexpected dataset"):
        dataset("train")


def test_training_inputs_and_clock_are_separate():
    obs = detector().sample(10, {"a": vehicle("east", 2)}, lights())
    for variant in "ABC":
        policy = StudentPolicy(Student(variant))
        policy.observe(obs)
        expected = policy.vector.copy()
        seen = []
        policy.model.register_forward_pre_hook(lambda model, inputs: seen.append(inputs))
        mask = np.array([True, False, True, False, False])
        policy.propose(mask)
        policy.observe(replace(obs, time_s=10.5))
        x, legal = seen[0]
        assert policy.vector is None and len(seen[0]) == 2
        np.testing.assert_array_equal(x.numpy()[0], expected[:177 if variant == "C" else 95])
        np.testing.assert_array_equal(legal.numpy()[0], mask)


def test_end_to_end_metric_distinguishes_missed_switch():
    result = score([0, 2, 3], [0, 0, 2], [1, 2, 2], np.ones((3, 5), bool))
    assert result["switch_recall"] == .5 and result["destination"] == .5
    assert result["correct_switch"] == 0 and result["invalid"] == 0
