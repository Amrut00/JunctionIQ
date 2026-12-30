"""Short integration tests. No validation or primary experiment is launched."""
import csv
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import pytest

torch = pytest.importorskip("torch")
from benchmarks.phase43 import behavior
from benchmarks.phase43_audit import audit_replay
from benchmarks.phase43_report import ARMS, METRICS, PROFILES, compare, differences
from junctioniq.safety import Engine, Timing
from test_safety import Script, sample
from training.checkpoint import load
from training.collect import allocate, collectors, receive, WorkerFailure
from training.config import Config
from training.parallel import train


def test_disjoint_streams_and_balanced_cycles():
    cfg = Config()

    def sequence():
        rng = np.random.default_rng(43)
        progress = dict(workers=4, issued=[0]*4, order=[])
        return [allocate(progress, cfg, i%4, rng) for i in range(400)]

    episodes = sequence()
    assert sequence() == episodes
    assert len({e["seed"] for e in episodes}) == 400
    assert all(10000 <= e["seed"] < 20000 for e in episodes)
    for i in range(0, 400, 10):
        assert sorted(v["index"] for v in episodes[i:i+10]) == list(range(10))


def test_mid_episode_interruption_and_global_cadence():
    cfg = Config(batch=4, capacity=64, hidden=(16,), warmup=8, budget=33,
                 frequency=4, sync=3, checkpoint=16, duration=130)
    with TemporaryDirectory() as d:
        root = Path(d)
        paused = train(cfg, root/"paused", 2, pilot=True, cancel=lambda n: n >= 12)
        saved = load(root/"paused/latest.pt")
        assert paused.steps == 12 and saved["updates"] == 2
        assert any(saved["progress"]["active"])
        journal = root/"paused/actions.csv"
        original = journal.read_bytes()
        journal.write_bytes(original+b"13,0\n")
        with pytest.raises(ValueError, match="log and checkpoint"):
            train(cfg, root/"paused", 2, resume=True, pilot=True)
        journal.write_bytes(original)
        resumed = train(cfg, root/"paused", 2, resume=True, pilot=True)
        direct = train(cfg, root/"direct", 2, pilot=True)
        assert direct.steps == resumed.steps == 33
        assert direct.updates == resumed.updates == 7 and resumed.syncs == 2
        for key in direct.replay.data:
            np.testing.assert_array_equal(direct.replay.data[key][:33], resumed.replay.data[key][:33])
        for p, q in zip(direct.online.parameters(), resumed.online.parameters()):
            assert torch.equal(p, q)
        with (root/"paused/actions.csv").open() as f:
            rows = list(csv.DictReader(f))
        assert [int(row["step"]) for row in rows] == list(range(1, 34))
        assert {row["worker"] for row in rows} == {"0", "1"}
        assert audit_replay(resumed, rows)["episodes_started"] >= 2
        with pytest.raises(ValueError, match="already complete"):
            train(cfg, root/"paused", 2, resume=True, pilot=True)
        with pytest.raises(ValueError, match="original configuration"):
            train(cfg, root/"paused", 4, resume=True, pilot=True)
        with pytest.raises(ValueError, match="fresh run"):
            train(cfg, root/"paused", 2, pilot=True)


def test_isolation_and_worker_error():
    cfg = Config(duration=20)
    with collectors(cfg, 2) as pipes:
        for i, pipe in enumerate(pipes):
            pipe.send(dict(index=0, seed=10000+i, actions=[]))
        replies = [receive(p) for p in pipes]
        assert len({r[2] for r in replies}) == len({r[3] for r in replies}) == 2
        pipes[0].send(-1)
        with pytest.raises(WorkerFailure):
            receive(pipes[0])
        pipes[1].send(0)
        assert receive(pipes[1])[0][4]["time_s"] == 10


def test_between_opportunity_attribution():
    engine = Engine(Script(), Timing(interval=1))
    for _ in range(600):
        engine.tick(sample(engine), True)
    row = behavior(engine, 300, 1)
    assert row["off_grid"] == row["between"] == engine.counts["fairness"] > 0
    assert row["voluntary"] == 0 and row["supervised_pct"] == 100
    assert row["choices"]+row["forced"] == row["opportunities"]
    assert row["requested_HOLD"] == row["opportunities"]


def test_only_matched_differences():
    rows = [dict(scenario=name, seed=seed, side="total", controller=arm,
                 demand_sha256=f"{name}-{seed}", **dict.fromkeys(METRICS, str(i+1)))
            for name in PROFILES for seed in range(20000, 20003) for i, arm in enumerate(ARMS)]
    means, deltas = compare(rows)
    assert len(means) == 91 and len(deltas) == 1170
    assert deltas[0]["difference"] == 5 and deltas[0]["percent"] == 500
    assert differences(2, 0) == (2, None)
    assert differences(1, None) == (None, None)
    assert differences(3, 4) == (-1, -25)
    with pytest.raises(ValueError, match="Duplicate"):
        compare(rows + rows[:1])
    with pytest.raises(ValueError, match="Unmatched"):
        compare(rows[:-1])
    rows[0]["demand_sha256"] = "unrelated"
    with pytest.raises(ValueError, match="Unmatched"):
        compare(rows)
