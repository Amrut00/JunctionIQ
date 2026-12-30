from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from signal import SIGINT, getsignal

import numpy as np
import pytest

torch = pytest.importorskip("torch")

from benchmarks.dqn import collect
from junctioniq.environment import JunctionEnv
from training.agent import Agent, targets
from training.checkpoint import load, restore, save
from training.config import Config
from training.evaluate import learner
from training.replay import Replay
from training import train

SMALL = Config(hidden=(16,), batch=4, capacity=8, warmup=4, frequency=2, sync=2, budget=8)
X = np.zeros(95, np.float32)
MASK = np.array([1, 0, 1, 0, 0], np.int8)


@pytest.fixture
def experiment_dir():
    with TemporaryDirectory() as directory:
        yield Path(directory)


def result(a=0, end=False, limit=False, **kwargs):
    info = dict(action_mask=MASK.copy(), elapsed_s=19., executed=a, requested=a,
                valid=True, intervention=False, bootstrap=True, discard=False)
    info.update(kwargs)
    return X.copy(), -1., end, limit, info


def test_network_and_actions():
    agent = learner(Config(), "cpu")
    assert [layer.out_features for layer in agent.online if isinstance(layer, torch.nn.Linear)] == [256, 256, 128, 5]
    assert sum(p.numel() for p in agent.online.parameters()) == 123909
    assert agent.replay.nbytes == 78600000
    assert agent.online(torch.zeros(3, 95)).shape == (3, 5)
    with torch.no_grad():
        agent.online[-1].bias.copy_(torch.tensor([1., 1e6, 2., 0., 0.]))
    assert agent.select([X], [MASK])[0] == 2
    choices = agent.select([X]*4000, [MASK]*4000, 1)
    assert set(choices) == {0, 2}
    assert abs(np.mean(choices)-1) < .06
    for epsilon in (0, 1):
        assert agent.select([X], [[0, 0, 0, 1, 0]], epsilon)[0] == 3
        with pytest.raises(ValueError):
            agent.select([X], [[0]*5], epsilon)


def test_discount_mask_terminal_and_truncation():
    values = torch.tensor([[4., 999.], [4., 999.], [-torch.inf, -torch.inf]])
    valid = torch.tensor([[True, False], [True, False], [False, False]])
    boot = torch.tensor([True, True, False])
    dt = torch.tensor([1., 19., 8.])
    expected = torch.tensor([-1+4*.995, -1+4*.995**19, -1.])
    torch.testing.assert_close(targets(-torch.ones(3), dt, boot, values, valid, .995), expected)
    with pytest.raises(ValueError):
        targets(-torch.ones(3), dt, ~boot, values, valid, .995)


def test_replay():
    replay = Replay(3, 95, 5)
    assert not replay.add(X, MASK, 0, result(discard=True), 0)
    assert replay.size == 0
    with pytest.raises(ValueError):
        replay.add(X, MASK, 1, result(1), 0)
    for k in range(4):
        replay.add(X+k, MASK, 2, result(2, end=k==1, limit=k==2, executed=0, intervention=True), k%2)
    assert replay.cursor == 1 and replay.size == 3
    assert list(replay.data["state"][:, 0]) == [3, 1, 2]
    assert list(replay.data["bootstrap"]) == [True, False, True]
    assert replay.data["truncated"][2] and replay.data["terminated"][1]
    assert replay.data["action"][0] == 2 and replay.data["executed"][0] == 0
    batch = replay.sample(4000, np.random.default_rng(42))
    assert batch["state"].shape == (4000, 95) and batch["mask"].shape == (4000, 5)
    assert abs(batch["scenario"].mean()-.5) < .04
    np.testing.assert_array_equal(batch["state"], replay.sample(4000, np.random.default_rng(42))["state"])


@pytest.mark.parametrize("device", ["cpu", pytest.param("cuda", marks=pytest.mark.skipif(
    not torch.cuda.is_available(), reason="No CUDA device"))])
def test_gradient_sync_resume(device, experiment_dir):
    tmp_path = experiment_dir
    agent = learner(SMALL, device)
    target = agent.target[-1].bias.detach().clone()
    for i in range(4):
        metrics = agent.observe(X, MASK, 0, result(), 0)
        assert (metrics is None) == (i < 3)
    assert agent.updates == 1 and torch.equal(target, agent.target[-1].bias)
    assert not torch.equal(target, agent.online[-1].bias)
    save(tmp_path, "test", agent, {"episodes": 2})
    duplicate = learner(SMALL, device)
    assert restore(duplicate, load(tmp_path/"test.pt")) == {"episodes": 2}
    for current in (agent, duplicate):
        for _ in range(2):
            current.observe(X, MASK, 0, result(), 0)
        assert current.syncs == 1
        assert all(torch.equal(p, q) for p, q in zip(current.online.parameters(), current.target.parameters()))
    assert all(torch.equal(p, q) for p, q in zip(agent.online.parameters(), duplicate.online.parameters()))
    assert agent.select([X], [MASK])[0] == duplicate.select([X], [MASK])[0]


def test_learns_known_legal_optimum():
    agent = Agent(replace(SMALL, lr=.03), 95, 5, "cpu")
    with torch.no_grad():
        agent.online[-1].weight.zero_()
        agent.online[-1].bias.copy_(torch.tensor([0., 50., -.5, 0., 0.]))
    assert agent.select([X], [MASK])[0] == 0
    for a in (0, 2):
        _, _, end, limit, info = result(a, end=True)
        agent.replay.add(X, MASK, a, (X, 1. if a else -1., end, limit, info), 0)
    for _ in range(100):
        agent.update(agent.replay.sample(16, agent.rng))
    assert agent.online(torch.tensor(X)).argmax().item() == 1
    assert agent.select([X], [MASK])[0] == 2


@pytest.mark.parametrize("offset", [1, 4, 10])
def test_locked_cutoff(offset):
    with JunctionEnv(stop_at_locked_limit=True) as env:
        def setup(duration):
            _, info = env.reset(seed=42, options=dict(scenario="heavy", duration=duration))
            while not info["action_mask"][1:].any():
                _, _, _, end, info = env.step(0)
                assert not end
            return int(np.flatnonzero(info["action_mask"][1:])[0])+1
        setup(300)
        action = setup(env.runner.time+offset)
        _, _, _, limit, info = env.step(action)
        assert limit and not info["bootstrap"] and info["elapsed_s"] == offset
        assert info["action_mask"].tolist() == [1, 0, 0, 0, 0]


def test_exact_interval_and_truncation():
    with JunctionEnv(interval_gamma=.95, stop_at_locked_limit=True) as env:
        env.reset(seed=42, options=dict(scenario="heavy", duration=60))
        costs = []
        sample = env.ledger.sample
        def record(*args):
            before = env.ledger.balances()
            sample(*args)
            costs.append(env.ledger.cost(before)[0])
        env.ledger.sample = record
        while True:
            costs.clear()
            _, reward, _, limit, info = env.step(0)
            assert reward == pytest.approx(sum(v*.95**(.5*i) for i, v in enumerate(costs)))
            assert info["undiscounted_reward"] == pytest.approx(sum(costs))
            if limit:
                break
        assert env.runner.metrics.summary()["inclusive_delay_s"] > 0
    with JunctionEnv(stop_at_locked_limit=True) as env:
        env.reset(seed=42, options=dict(duration=10))
        assert env.step(0)[4]["bootstrap"]
        env.reset(seed=42, options=dict(duration=5))
        assert not env.step(0)[4]["bootstrap"]


def test_interrupt_and_boundary_resume(experiment_dir, monkeypatch):
    tmp_path = experiment_dir
    monkeypatch.setattr(train, "evaluate", lambda _: [dict(mean_inclusive_s=1.)])
    original = Agent.observe
    def interrupt(self, *args):
        stats = original(self, *args)
        if self.steps == 4:
            getsignal(SIGINT)(SIGINT, None)
        return stats
    monkeypatch.setattr(Agent, "observe", interrupt)
    cfg = replace(SMALL, duration=10)
    partial = train.train(cfg, tmp_path/"paused", "cpu")
    assert partial.steps == 4
    saved = load(tmp_path/"paused/latest.pt")
    assert not saved["progress"]["partial"]
    monkeypatch.setattr(Agent, "observe", original)
    resumed = train.train(cfg, tmp_path/"paused", "cpu", saved=saved)
    direct = train.train(cfg, tmp_path/"full", "cpu")
    assert torch.equal(resumed.online[-1].bias, direct.online[-1].bias)
    np.testing.assert_array_equal(resumed.replay.data["scenario"], direct.replay.data["scenario"])


def test_isolated_spawn():
    n, processes = collect(learner(SMALL, "cpu"), 2, 10)
    assert n == 4 and len(processes) == 4
