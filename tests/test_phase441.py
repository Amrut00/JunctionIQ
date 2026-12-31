from dataclasses import replace
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import pytest

torch = pytest.importorskip("torch")
from benchmarks.phase441 import LegalHold, legal_hold
from benchmarks.phase441_branches import pick
from benchmarks.phase441_report import aggregate, distribution, validate_case
from junctioniq.environment import ACTIONS
from junctioniq.safety import Engine, Timing
from test_dqn import MASK, SMALL, X, result
from test_safety import Script, run, sample
from training.agent import double_targets, targets
from training.checkpoint import load, save, restore
from training.config import Config
from training.diagnostics import SAMPLE, SampleAudit
from training.evaluate import learner

DOUBLE = replace(SMALL, algorithm="double_dqn")


def test_paired_targets_masked_selection_and_elapsed_discount():
    q = torch.tensor([[1., 3., 1000.]]*4, requires_grad=True)
    target = torch.tensor([[8., 2., 999.]]*4, requires_grad=True)
    legal = torch.tensor([[True, True, False], [True, False, False], [False]*3, [False]*3])
    boot = torch.tensor([True, True, False, False])
    elapsed = torch.tensor([1., 19., 2., 3.])
    reward = -torch.ones(4)
    y = double_targets(reward, elapsed, boot, q, target, legal, .995)
    assert not y.requires_grad
    torch.testing.assert_close(y, torch.tensor([2*.995-1, 8*.995**19-1, -1., -1.]))
    assert targets(reward, elapsed, boot, target, legal, .995)[0].item() == pytest.approx(8*.995-1)
    with pytest.raises(ValueError, match="Empty"):
        double_targets(reward, elapsed, ~boot, q, target, legal, .995)


def test_requested_action_and_real_sample_audit():
    with TemporaryDirectory() as d:
        root = Path(d)
        agent = learner(DOUBLE, "cpu")
        agent.audit = SampleAudit(root, 0)
        with torch.no_grad():
            agent.online[-1].bias.copy_(torch.tensor([1., 999., 4., 0., 0.]))
            agent.target[-1].bias.copy_(torch.tensor([8., 999., 2., 0., 0.]))
        agent.observe(X, MASK, 2, result(2, discard=True), 0)
        assert agent.steps == 0
        for _ in range(4):
            agent.observe(X, MASK, 2, result(2, limit=True, executed=0), 0)
        rows = np.fromfile(root/"samples.bin", dtype=SAMPLE)
        assert len(rows) == 4 and all(rows["action"] == 2) and rows["disagree"].all()
        np.testing.assert_allclose(rows["gap"], 6*.995**19, rtol=1e-5)
        np.testing.assert_allclose(rows["td"], 2*.995**19-1-4, rtol=1e-5)
        with pytest.raises(ValueError, match="disagree"):
            SampleAudit(root, 3)
        for flags in (dict(end=True), dict(limit=True, bootstrap=False)):
            agent.observe(X, MASK, 0, result(action_mask=np.zeros(5, bool), **flags), 0)
        assert not agent.replay.data["bootstrap"][4:6].any()


def test_phase_config_and_legacy_reload():
    def config(phase):
        return Config(**json.loads(Path(f"training/phase{phase}.json").read_text()))
    assert config(441) == replace(config(43), algorithm="double_dqn")
    with pytest.raises(ValueError, match="algorithm"):
        Config(algorithm="unknown")
    with TemporaryDirectory() as d:
        for cfg in (SMALL, DOUBLE):
            agent = learner(cfg, "cpu")
            for _ in range(4):
                agent.observe(X, MASK, 0, result(), 0)
            save(Path(d), "snapshot", agent, {})
            snapshot = load(Path(d)/"snapshot.pt")
            if cfg == SMALL:
                del snapshot["config"]["algorithm"]
            copy = learner(Config(**snapshot["config"]), "cpu")
            restore(copy, snapshot)
            assert copy.cfg == cfg and copy.steps == 4
            for model in ("online", "target"):
                assert torch.equal(getattr(copy, model)(torch.from_numpy(X)),
                                   getattr(agent, model)(torch.from_numpy(X)))
            with pytest.raises(ValueError, match="mismatch"):
                restore(learner(SMALL if cfg == DOUBLE else DOUBLE, "cpu"), snapshot)


def test_legal_hold_and_supervised_maximum():
    assert LegalHold().select([], [[1, 0, 1], [0, 1, 1], [0, 0, 1]]) == [0, 1, 2]
    with pytest.raises(ValueError):
        legal_hold([False]*5)
    e = Engine(Script(), Timing(interval=1))
    demand = ("north", "east")
    run(e, 44.5, demand)
    obs = sample(e, demand)
    mask = [a in e.legal_green(obs) for a in ACTIONS]
    assert not mask[0] and ACTIONS[legal_hold(mask)].side == "east"
    event = e.tick(obs, proposal=ACTIONS[0])
    assert event["override"] == "safety" and e.stage == "yellow"
    run(e, 3, demand)
    assert e.stage == "all_red"
    run(e, 5.5, demand)
    assert e.stage == "all_red"
    run(e, .5, demand)
    assert e.stage == "green" and e.side == "east"


def test_matching_and_pooled_rates():
    rows = [dict(side=s, seed=20000, scenario="low", controller="best", demand_sha256="same")
            for s in ("total", "north", "east", "south", "west")]
    rows[0].update(green_s=600, transition_s=300, unaccounted=0, collisions=0, teleports=0,
                   uncleared=0, decisions=10, opportunities=10, agreed=9, forced=1,
                   choices=9, free_holds=8, eligible=8, eligible_holds=8)
    validate_case(rows, "low", 20000, "best", "same")
    rows[-1]["demand_sha256"] = "other"
    with pytest.raises(ValueError, match="Unmatched"):
        validate_case(rows, "low", 20000, "best", "same")
    pooled = aggregate([rows[0], dict(rows[0], decisions=1, agreed=0)])
    assert pooled["agreement_pct"] == pytest.approx(900/11)
    assert pooled["optional_hold_pct"] == 100
    assert distribution([1, 2, 3])["p50"] == 2
    with pytest.raises(ValueError):
        distribution([float("nan")])


def test_prespecified_branch_selection():
    rows = [dict(time_s=t, service_slack_s=s, action=a)
            for t, s, a in [(110, 1, 0), (140, 2, 0), (132, 2, 0), (200, 1, 1)]]
    assert pick(rows, 1)["time_s"] == 132
