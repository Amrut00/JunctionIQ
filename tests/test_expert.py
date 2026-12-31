from collections import Counter
from dataclasses import replace
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import pytest

from benchmarks.expert import ACTIONS_TEXT, Capture, ENTRY, SCENARIOS, classify, plan
from benchmarks.expert_audit import duplicates, nearest
from junctioniq.controllers import Action
from junctioniq.environment.expert_features import DIVISORS, EXTRA, SensorHistory
from junctioniq.environment.features import Encoder, NAMES, SCALES
from junctioniq.safety import Engine
from training.demonstrations import Demonstrations, VERSION, features, manifest, read_episode
from test_actuated import detector, lights, vehicle


def test_allocation():
    cases = plan()
    assert plan() == cases
    assert len(cases) == 590 and len({seed for _, seed, _ in cases}) == len(cases)
    assert all(10000 <= seed < 20000 for _, seed, _ in cases)
    assert all(Counter(g for name, _, g in cases if name == s)
               == {"train": 47, "development": 6, "audit": 6} for s in SCENARIOS)


@pytest.mark.parametrize("mask,proposal,review,expected", [
    ("10100", 0, True, "hold"), ("10100", 2, True, "switch"),
    ("10100", 0, False, "scheduled_wait"), ("00100", 2, True, "single"),
    ("00110", 2, True, "mandatory_destination"), ("00110", 0, True, "override"),
    ("10100", 3, True, "override"), ("10000", 0, False, "single")])
def test_labels(mask, proposal, review, expected):
    event = dict(phase="green", elapsed_s=20, override=None, accepted=True,
                 applied=tuple(Action)[proposal], fallback=None)
    mask = [c == "1" for c in mask]
    assert classify(mask, proposal, event, True, review) == expected
    assert classify(mask, proposal, event, False, review) == "invalid"
    assert classify(mask, proposal, dict(event, override="safety"), True, review) == "override"
    assert classify(mask, proposal, dict(event, phase="yellow"), True, review) == "locked"
    assert classify(mask, proposal, dict(event, fallback="SENSOR_FAILURE"), True, review) == "invalid"


def test_pre_action_capture_and_control_alignment():
    sensor, base = detector(), Encoder()
    engine = Engine(ENTRY.factory(), ENTRY.timing)
    capture = Capture(engine)
    for tick in range(1, 21):
        obs = sensor.sample(tick/2, {"one": vehicle("east", 2)}, lights(elapsed=tick/2))
        base.track(obs)
        capture.before(obs, True)
        assert engine.counts["calls"] == (tick-1)//2
        event = engine.tick(obs)
        if tick % 2 == 0:
            capture.after(event, engine.controller.congested)
            np.testing.assert_array_equal(capture.rows[-1]["base"], base.encode(obs))
    row = capture.rows[-1]
    assert row["mask"] == [True, False, True, False, False]
    assert row["label"] == "switch" and row["request"] == row["executed"] == 2
    assert row["phase"] == "green" and row["time"] == row["elapsed"] == 10
    assert engine.stage == "yellow" and engine.counts["calls"] == 10
    with pytest.raises(ValueError, match="Misaligned"):
        capture.after(dict(event, time_s=9), False)


def test_causal_memory_and_reset():
    history = SensorHistory()
    sensor = detector()
    rows = {f"{s}{j}": vehicle(s, 3+j*6, lane=0)
            for s in ("north", "east", "south") for j in range(5)}
    first = sensor.sample(1, rows, lights())
    x = history.update(first)
    assert len(x) == len(EXTRA) == 82 and x[-2] == 1 and x[-1] == .25
    assert x[2] == x[3] == 0
    after = sensor.sample(2, rows, lights(None))
    y = history.update(after)
    assert y[3] == .25 and y[4] == .5 and x[3] == 0
    assert SensorHistory().update(after)[3] == 0
    for t in range(3, 19):
        z = history.update(sensor.sample(t, {}, lights(None)))
        assert z[4] == 0 and z[-2] == (t <= 17)
    with pytest.raises(ValueError):
        history.update(first)


def test_identical_base_different_review_and_action():
    obs = detector().sample(10, {"entry": vehicle("east", 4)}, lights())
    later = replace(obs, time_s=11)
    east = obs.approaches["east"]
    later = replace(later, approaches=dict(obs.approaches, east=replace(
        east, detection=replace(east.detection, last_near_s=11))))
    np.testing.assert_array_equal(Encoder().encode(obs), Encoder().encode(later))
    assert ENTRY.factory().decide(obs) == Action.REQUEST_EAST
    assert ENTRY.factory().decide(later) == Action.HOLD
    assert SensorHistory().update(obs)[-1] != SensorHistory().update(later)[-1]


def test_load_hysteresis_changes_review_with_identical_current_sensors():
    # Only the prior public detector snapshot differs between the two streams.
    busy = {f"{s}{j}": vehicle(s, 3+j*6) for s in ("north", "east", "south") for j in range(5)}
    now = detector().sample(11, {"one": vehicle("east", 4)}, lights(elapsed=11))
    for rows, expected in (({}, Action.HOLD), (busy, Action.REQUEST_EAST)):
        expert, history = ENTRY.factory(), SensorHistory()
        previous = detector().sample(10, rows, lights())
        history.update(previous)
        expert.decide(previous)
        assert bool(history.update(now)[-2]) == bool(rows)
        assert expert.decide(now) == expected


def test_identical_optional_review_state_hides_productive_discharge():
    # Synthetic public detector contracts. Same recent total, different crossing age.
    rows = {f"{s}{j}": vehicle(s, 20+j*6) for s in ("north", "east", "south") for j in range(5)}
    obs = detector().sample(15, rows, lights(elapsed=15))
    engine = Engine(ENTRY.factory(), ENTRY.timing)
    engine.now = 14.5
    a = obs.approaches["north"]
    vectors, masks, actions = [], [], []
    for last, duration in [(14, 1.5), (9, 0)]:
        flow = replace(a.flow, discharges=1, last_discharge_s=last, productive_s=duration)
        side = replace(a, flow=flow, lane_discharges=(0, 1, 0))
        snapshot = replace(obs, approaches=dict(obs.approaches, north=side))
        vectors.append(Encoder().encode(snapshot))
        masks.append(engine.legal_green(snapshot))
        expert = ENTRY.factory()
        actions.append(expert.decide(snapshot))
        assert expert.decision and actions[-1] in masks[-1]
        assert SensorHistory().update(snapshot)[16] == pytest.approx(duration/45)
    np.testing.assert_array_equal(*vectors)
    assert masks[0] == masks[1]
    assert actions == [Action.HOLD, Action.REQUEST_EAST]


def test_history_cannot_read_future_or_audit():
    data = dict(base=np.arange(950).reshape(10, 95), extra=np.ones((10, 82)), request=np.arange(10))
    for rep in "ABC":
        before = features(data, np.array([6]), rep)
        data["base"][7:] += 1
        data["extra"][7:] += 1
        data["request"] += 3
        np.testing.assert_array_equal(before, features(data, np.array([6]), rep))
    np.testing.assert_array_equal(features(data, np.array([6]), "B")[0, ::95], [570, 475, 95])
    with pytest.raises(ValueError):
        features(data, np.array([1]), "B")


def test_matching_support_and_exact_disagreement():
    x = np.array([[.1], [.2], [.1], [.1], [.1]])
    keys = np.array([1, 2, 2, 3, 1])
    train = np.arange(5) < 2
    j, dist = nearest(x, keys, train, ~train)
    assert j.tolist() == [-1, -1, 1, -1, 0]
    assert np.isinf(dist[3]) and dist[2] == pytest.approx(.1)
    assert duplicates(x, keys, np.arange(5), np.arange(5)) == {"groups": 1, "conflicts": 1}
    with pytest.raises(ValueError):
        nearest(x, keys, train, train)


@pytest.fixture
def shard_root():
    with TemporaryDirectory() as folder:
        yield Path(folder)


def test_loader_integrity_and_reproduction(shard_root):
    tmp_path = shard_root
    k = 9
    label = np.full(900, "locked")
    label[k] = "switch"
    d = dict(base=np.zeros((900, 95), np.float32), extra=np.zeros((900, 82), np.float32),
             time=np.arange(1, 901), mask=np.ones((900, 5), bool), primary=np.array([k]),
             excluded=np.delete(np.arange(900), k), request=np.full(900, 2), executed=np.full(900, 2),
             label=label, voluntary=label == "switch", review=np.ones(900, bool), valid=np.ones(900, bool),
             override=np.full(900, ""), phase=np.full(900, "green"), elapsed=np.arange(1, 901))
    file = tmp_path / "low-10000.npz"
    np.savez_compressed(file, **d)
    ep = dict(episode=file.stem, scenario="low", seed=10000, group="train",
              demand_sha256="a"*64, sha256=sha256(file.read_bytes()).hexdigest(),
              counts={"locked": 899, "switch": 1})
    meta = dict(version=VERSION, observation="95+sensor-v1", duration_s=900, actions=ACTIONS_TEXT,
                names=NAMES, extra=EXTRA, divisors=DIVISORS, episodes=[ep], counts=ep["counts"],
                base_divisors=SCALES.tolist()*4 + [1]*9 + [45, 10])
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps(meta))
    for rep, size in zip("ABC", (95, 285, 177)):
        dataset = Demonstrations(tmp_path, "train", rep)
        x, mask, y = dataset[0]
        assert len(dataset) == 1 and len(x) == size and mask[y] and y == 2
        np.testing.assert_array_equal(x, Demonstrations(tmp_path, "train", rep)[0][0])
    meta["episodes"].append(dict(ep, group="audit"))
    path.write_text(json.dumps(meta))
    with pytest.raises(ValueError, match="overlapping"):
        manifest(tmp_path)
    d["mask"][k, 2] = False
    np.savez_compressed(file, **d)
    with pytest.raises(ValueError, match="Digest"):
        read_episode(tmp_path, ep)
    ep["sha256"] = sha256(file.read_bytes()).hexdigest()
    with pytest.raises(ValueError, match="voluntary"):
        read_episode(tmp_path, ep)
