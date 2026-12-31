"""Independent reward checks. No optimizer or training experiment."""
from dataclasses import replace
import json
from math import fsum
from pathlib import Path

import numpy as np
import pytest

from junctioniq.environment import JunctionEnv
from training.collect import collectors, receive
from training.config import Config

GAMMA = .995


def config(phase: int) -> Config:
    return Config(**json.loads(Path(f"training/phase{phase}.json").read_text(encoding="utf8")))


def test_exact_is_only_experimental_change():
    before, after = config(441), config(442)
    assert not before.exact
    assert after == replace(before, exact=True)
    assert after.algorithm == "double_dqn" and after.gamma == GAMMA
    with pytest.raises(ValueError):
        JunctionEnv(interval_gamma=1.01)


def discounted(rewards: list[float], gamma: float) -> float:
    return fsum(r * gamma**(i / 2) for i, r in enumerate(rewards))


def test_partition_and_single_continuation_discount():
    torch = pytest.importorskip("torch")
    from training.agent import double_targets

    rewards = [-2., -.5, 0., -1., -4., -1., -.5, -3.]
    expected = discounted(rewards, GAMMA)
    assert discounted(rewards[:1], GAMMA) == -2.
    for split in range(1, len(rewards)):
        first = discounted(rewards[:split], GAMMA)
        rest = discounted(rewards[split:], GAMMA)
        # Target's preferred action is deliberately different from the online choice.
        y = double_targets(torch.tensor([first]), torch.tensor([split/2]), torch.tensor([True]),
                           torch.tensor([[2., 0.]]), torch.tensor([[rest, 9.]]),
                           torch.tensor([[True, True]]), GAMMA)
        assert y.item() == pytest.approx(expected)
    assert discounted(rewards, 1.) == sum(rewards)


@pytest.mark.parametrize("gamma", [GAMMA, 1.])
def test_integrated_half_steps_and_locked_cutoff(gamma):
    # Use the operational metrics as an independent oracle, without reading Ledger.
    with JunctionEnv(interval_gamma=gamma, stop_at_locked_limit=True) as env:
        _, info = env.reset(seed=42, options=dict(scenario="heavy", duration=180.5))
        r = env.runner
        advance = r.step
        costs = [0.]
        pending = []
        stages = []

        def tick(**kwargs):
            obs = advance(**kwargs)
            m = r.metrics.summary()
            costs.append(m["inclusive_delay_s"])
            pending.append(m["pending_delay_s"])
            stages.append(obs.signal.stage)
            return obs

        r.step = tick
        total = raw = 0.
        checked_hold = checked_switch = False
        while True:
            start = len(costs)-1
            mask = info["action_mask"]
            alternatives = np.flatnonzero(mask[1:])+1
            action = int(alternatives[0]) if len(alternatives) and (checked_hold or not mask[0]) else 0
            _, reward, end, limit, info = env.step(action)
            assert info["valid"] and not info["discard"] and not end
            dt = info["elapsed_s"]
            increments = [-float(x)/100 for x in np.diff(costs[start:])]
            assert len(increments) == 2*dt
            assert reward == pytest.approx(discounted(increments, gamma), abs=1e-10)
            assert info["undiscounted_reward"] == pytest.approx(fsum(increments))
            if gamma == 1:
                assert reward == pytest.approx(info["undiscounted_reward"])
            raw += info["undiscounted_reward"]
            total += gamma**(start/2)*reward
            if start == 0:
                assert dt == 10 and action == 0
            elif action and not limit:
                assert dt >= 19 and "all_red" in stages[start:]
                assert any(s.endswith("_yellow") for s in stages[start:])
                checked_switch = True
            elif not action and dt == 1:
                checked_hold = True
            if limit:
                assert not info["bootstrap"] and info["time_s"] == 180.5
                assert dt % 1 == .5
                break
        assert checked_hold and checked_switch and max(pending) > 0
        assert len(costs) == 362 and costs[-1] > 0
        assert -100*raw == pytest.approx(costs[-1])
        assert total == pytest.approx(discounted(list(-np.diff(costs)/100), gamma))


def test_each_collector_uses_exact_reward_and_raw_accounting():
    cfg = replace(config(442), duration=60)
    with collectors(cfg, 4) as pipes:
        masks = []
        for p in pipes:
            p.send(dict(index=cfg.scenarios.index("heavy"), seed=42, actions=[]))
            masks.append(receive(p)[1])
        raw = np.zeros(4)
        changed = np.zeros(4, dtype=bool)
        for _ in range(61):
            for p, mask in zip(pipes, masks):
                p.send(int(np.flatnonzero(mask)[0]))
            for i, p in enumerate(pipes):
                (_, reward, _, limit, info), summary = receive(p)
                assert info["valid"] and not info["discard"]
                masks[i] = info["action_mask"]
                raw[i] += info["undiscounted_reward"]
                changed[i] |= reward > info["undiscounted_reward"]+1e-8
                if limit:
                    assert -100*raw[i] == pytest.approx(summary["inclusive_delay_s"])
            if limit:
                break
        assert limit and changed.all() and np.allclose(raw, raw[0])


def test_audit_rejects_raw_accounting_and_replay_errors():
    pytest.importorskip("torch")
    from benchmarks.phase442_diagnostics import reconcile, timing_rows

    actions = [dict(worker=i, seed=i, requested=0, duration=1., raw_reward=-1., exact_reward=-.999)
               for i in range(4)]
    episodes = [dict(seed=i, reward=-1., inclusive_delay_s=100.) for i in range(4)]
    replay = np.full(4, -.999, dtype=np.float32)
    reconcile(actions, episodes, replay)
    timing = timing_rows(actions)
    assert timing[0]["cost_reduction_pct"] == pytest.approx(.1)
    with pytest.raises(AssertionError):
        reconcile(actions, episodes, -np.ones(4))
    with pytest.raises(ValueError, match="accounting"):
        reconcile(actions, [dict(e, inclusive_delay_s=80.) for e in episodes], replay)
    with pytest.raises(ValueError, match="collectors"):
        reconcile([dict(r, worker=0) for r in actions], episodes, replay)
    with pytest.raises(ValueError, match="discounted cost"):
        timing_rows([dict(actions[0], exact_reward=-2.)])


def test_exact_output_isolation_and_missing_references():
    from benchmarks.phase442 import ROOT, locate, validate_archive
    from benchmarks.phase441 import ROOT as old

    assert locate("low", 20000, "double_best").is_relative_to(old)
    assert locate("low", 20000, "exact_final").is_relative_to(ROOT)
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr("benchmarks.phase442.read", lambda *_: [])
        with pytest.raises(ValueError, match="Incomplete historical"):
            validate_archive([])
