import json
import xml.etree.ElementTree as ET
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest
import traci.constants as tc

from junctioniq.common.observations import DIRECTIONS
from junctioniq.simulation.four_way import vehicle
from junctioniq.simulation.observations import Observer, signal
from junctioniq.simulation.runner import Runner


def test_two_instances_and_replay():
    with Runner(42) as a, Runner(123) as b:
        assert a.port != b.port and a.proc.pid != b.proc.pid and a.tmp.name != b.tmp.name
        assert a.time == b.time == 0
        a.step()
        assert a.time == 0.5 and b.time == 0
        b.step(80)
        a.step(79)
        expected = a.observation.to_json(), a.metrics.summary()
        assert expected[0] != b.observation.to_json()
        old = a.proc
        a.reset()
        assert old.poll() == 0 and a.time == 0 and not a.metrics.crossed
        a.step(80)
        assert expected == (a.observation.to_json(), a.metrics.summary())
        a.close()
        b.step(2)
        assert b.time == 41
    assert b.proc.poll() == 0


def test_empty_signals_and_json():
    with Runner(routes=ET.Element("routes")) as r:
        assert r.done and r.visual is None
        assert r.metrics.summary()["mean_wait_s"] == 0
        obs = r.step(40)
        data = json.loads(obs.to_json())
        assert tuple(data["approaches"]) == DIRECTIONS
        assert set(data) == {"time_s", "valid", "missing", "signal", "source", "approaches"}
        assert all(not a.vehicles and not a.extent_m for a in obs.approaches.values())
        assert obs.signal.green == "north" and obs.signal.green_s == 20
        for steps, stage in [(1, "north_yellow"), (6, "all_red")]:
            light = r.step(steps).signal
            assert light.green is None and light.transitioning and light.green_s == 0
            assert light.stage == stage and light.elapsed_s == 0.5
        assert r.step(6).signal.green == "east"
        assert r.metrics.changes == 3


def test_region_and_unique_arrivals():
    lengths = {f"{s}_in_{i}": 150 for s in DIRECTIONS for i in range(3)}
    observer = Observer(lengths, 100, 30, 0.1)
    lights = signal("r" * 12, 1, {(s + "_in", str(i)): i for s in DIRECTIONS for i in range(3)})

    def row(lane, pos, speed, wait):
        return {tc.VAR_LANE_ID: lane, tc.VAR_LANEPOSITION: pos, tc.VAR_SPEED: speed,
                tc.VAR_WAITING_TIME: wait, tc.VAR_LENGTH: 5}

    rows = {"a": row("north_in_0", 113, 0, 7), "b": row("north_in_2", 120, 0.1, 0),
            "c": row("north_in_0", 49, 0, 8), "d": row("south_in_1", 50, 0, 2)}
    obs = observer.sample(10, rows, lights)
    a = obs.approaches["north"]
    assert (a.vehicles, a.queue, a.halting, a.extent_m) == (2, 1, 1, 42)
    assert (a.mean_wait_s, a.max_wait_s, a.speed_mps) == (3.5, 7, 0.05)
    assert (a.entries, a.rate_vph) == (2, 720)
    assert obs.approaches["south"].extent_m == 100
    rows["a"][tc.VAR_LANE_ID] = "north_in_1"
    a = observer.sample(20, rows, lights).approaches["north"]
    assert a.entries == 2 and a.lane_counts == (0, 1, 1) and a.lane_queues == (0, 1, 0)
    assert observer.sample(40, rows, lights).approaches["north"].entries == 0


def test_controlled_crossing_and_delay():
    routes = ET.Element("routes")
    for name in ("first", "second"):
        routes.append(vehicle("north", 1, "car", 0, name))
    with Runner(routes=routes, mode="visual") as r:
        assert r.geometry is r.geometry and len(r.geometry["movements"]) == 12
        assert len(r.geometry["stop_lines"]) == 12
        json.dumps(r.geometry, allow_nan=False)
        r.step()
        assert r.metrics.summary()["pending"] == 1
        assert not r.observation.approaches["north"].vehicles
        assert r.metrics.full["north"].vehicles == 1
        internal = early = False
        for _ in range(400):
            r.step()
            for v in r.visual["vehicles"]:
                if v["edge"].startswith(":"):
                    assert v["id"] not in r.metrics.crossed
                    internal = True
                if "_out" in v["edge"]:
                    assert v["id"] in r.metrics.crossed and v["id"] not in r.metrics.travel
                    early = True
            s = r.metrics.summary()
            assert s["due"] == s["pending"] + s["active"] + s["arrived"]
            if r.done:
                break
        assert internal and early and r.done and s["delayed"] == 1
        assert s["arrived"] == r.metrics.summary("north")["crossed"] == 2


def test_sumo_outputs():
    with TemporaryDirectory() as tmp:
        with Runner(42, mode="visual", output_dir=tmp) as r:
            samples = []
            for _ in range(200):
                obs = r.step()
                samples.append(([a.vehicles for a in obs.approaches.values()],
                                [a.queue for a in obs.approaches.values()], len(r.metrics.crossed)))
            json.dumps(r.visual, allow_nan=False)
        root = Path(tmp)
        crossed = set()
        frames = ET.parse(root / "tracks.xml").getroot()
        assert len(frames) == len(samples)
        for frame, sample in zip(frames, samples):
            visible = [v for v in frame if "_in_" in v.get("lane") and float(v.get("pos")) >= 179.5]
            crossed.update(v.get("id") for v in frame if "_out_" in v.get("lane"))
            counts, queues, total = sample
            for i, side in enumerate(DIRECTIONS):
                vs = [v for v in visible if v.get("lane").startswith(side)]
                assert counts[i] == len(vs)
                assert queues[i] == sum(float(v.get("speed")) < 0.1 for v in vs)
            assert len(crossed) == total
        trips = ET.parse(root / "trips.xml").getroot()
        assert len(trips) == len(r.metrics.wait)
        for v in trips:
            name = v.get("id")
            assert r.metrics.wait[name] == float(v.get("waitingTime"))
            assert r.metrics.delay[name] == float(v.get("departDelay"))
            if float(v.get("arrival")) >= 0:
                assert r.metrics.travel[name] == float(v.get("duration"))
        last = ET.parse(root / "summary.xml").getroot()[-1]
        s = r.metrics.summary()
        assert s["stopped_vehicle_s"] == 530 and s["mean_travel_s"] == 59.2
        for key, field in (("active", "running"), ("pending", "waiting"),
                           ("arrived", "arrived"), ("departed", "inserted")):
            assert s[key] == int(last.get(field))


def test_exception_cleanup():
    with pytest.raises(RuntimeError, match="intentional"):
        with Runner(mode="simulation") as r:
            path = Path(r.tmp.name)
            assert r.step() is None and r.visual is None and r.metrics is None
            raise RuntimeError("intentional")
    assert not path.exists() and r.proc.poll() == 0


def test_failed_start_cleanup(monkeypatch):
    def fail(*args, **kwargs):
        raise TimeoutError("startup")

    monkeypatch.setattr("traci.connect", fail)
    r = Runner()
    with pytest.raises(TimeoutError):
        r.start()
    assert r.proc.poll() is not None and r.tmp is None
