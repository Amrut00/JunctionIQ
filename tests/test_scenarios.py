import hashlib
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory
import xml.etree.ElementTree as ET

import pytest

from benchmarks.baseline import SEEDS, aggregate, conserve, drain
from junctioniq.simulation import four_way as scene
from junctioniq.simulation.demand import load, periods, presets
from junctioniq.simulation.runner import Runner


def xml(cfg):
    return ET.tostring(scene.demand(cfg))


@pytest.mark.parametrize("name", list(presets()))
def test_preset(name):
    assert len(presets()) == 9
    cfg = load(name)
    assert xml(cfg) == xml(load(name))
    assert xml(cfg) != xml(load(name, seed=123))
    assert not len(scene.demand(load(name, multiplier=0)))
    shortened = scene.demand(load(name, duration=450))
    times = [float(v.get("depart")) for v in shortened]
    assert times == sorted(times)
    assert all(0 <= t < 450 and t % 0.5 == 0 for t in times)


def test_original_and_matched_mix():
    assert hashlib.sha256(xml(load())).hexdigest() == (
        "6af63416b16096ac45c402e8cf120f2395b92e8e025ec9847facc91be621cb91")
    def movements(name):
        return [(v.get("id"), v.get("depart"), v.get("departLane"), v[0].get("edges"))
                for v in scene.demand(load(name))]
    assert movements("balanced") == movements("mixed_traffic")


def test_independence_and_custom_file():
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "custom.json"
        path.write_text(json.dumps({"name": "custom", "rates": {"north": 0, "east": 600},
                                    "turns_by_side": {"east": dict(left=1, straight=0, right=0)}}))
        routes = scene.demand(load(path))
    assert all(not v.get("id").startswith("north") for v in routes)
    assert all(v.get("departLane") == "0" for v in routes if v.get("id").startswith("east"))
    for side in ("south", "west"):
        def subset(items):
            return [ET.tostring(v) for v in items if v.get("id").startswith(side)]
        assert subset(routes) == subset(scene.demand(load()))
    assert load("directional_imbalance", dominant="west")["rates"] == {"west": 900}


def test_intervals():
    cfg = load("sudden_surge", dominant="east")
    def rate(t):
        return next(p.rate for p in periods(cfg, "east") if p.start <= t < p.end)
    assert [rate(t) for t in (299.5, 300, 599.5, 600)] == [300, 1200, 1200, 300]
    assert periods(cfg, "north")[0].rate == 300
    cfg = load(rate_per_hour=0, segments=[dict(start=10, end=15, side="west", rate=36000)])
    vehicles = scene.demand(cfg)
    assert len(vehicles) and all(10 <= float(v.get("depart")) < 15 for v in vehicles)
    assert len({v.get("depart") for v in vehicles}) < len(vehicles)


EVENT = dict(start=100, end=300, side="north", rate=0)


@pytest.mark.parametrize("options", [
    {"seed": -1}, {"seed": False}, {"rates": {"south": math.nan}},
    {"rates": {"north": -1}}, {"rate_per_hour": math.inf}, {"rates": {"up": 10}},
    {"multiplier": -1}, {"multiplier": math.nan}, {"duration": 0}, {"duration": 2.2},
    {"mix": {"train": 1}}, {"turns_by_side": {"north": dict(left=1, straight=1, right=0)}},
    {"segments": [EVENT, dict(EVENT, start=200)]}, {"segments": [dict(EVENT, start=300)]},
    {"segments": [dict(EVENT, end=901)]}, {"segments": [dict(EVENT, rate=-1)]},
    {"segments": [dict(EVENT, start=10.1)]}, {"segments": [dict(EVENT, side="bad")]},
])
def test_invalid(options):
    with pytest.raises(ValueError):
        load(**options)


def test_replay_gap_and_reset():
    routes = ET.Element("routes")
    routes.append(scene.vehicle("east", 0, "truck", 140, "later"))
    with Runner(routes=routes) as a, Runner(routes=routes) as b:
        a.step(280)
        b.step(280)
        assert not a.done and a.observation == b.observation
        assert a.observation.approaches["east"].entries == 0
        row = a.metrics.summary()
        assert row["remaining_scheduled"] == row["future"] == 1
        assert row["unfinished"] == row["outstanding_due"] == row["due"] == 0
        assert a.step() == b.step()
        assert a.metrics.summary()["active"] == 1
        a.reset(scenario="heavy", seed=777, multiplier=0)
        assert a.done and a.cfg["name"] == "heavy" and not a.metrics.schedule
        assert not b.done
    assert a.proc.poll() == b.proc.poll() == 0


def test_spillback_and_bounded_replay():
    routes = ET.Element("routes")
    for i in range(65):
        routes.append(scene.vehicle("west", 1, "bus", 0, f"bus{i}"))
    with TemporaryDirectory() as tmp, Runner(routes=routes) as sim:
        sim.step()
        row = sim.metrics.summary()
        assert row["pending"] == 64 and row["pending_delay_s"] == 32
        assert row["mean_inclusive_s"] == 32 / 65
        sim.step(149)
        row = sim.metrics.summary()
        conserve(row)
        assert row["pending"] > 0
        assert row["queue"] > sim.observation.approaches["west"].queue
        assert row["inclusive_delay_s"] == sum(sim.metrics.wait.values()) + sum(
            sim.metrics.delay.values()) + row["pending"] * 75
        tail = drain(sim, Path(tmp), 30)
        assert tail["pending"] > 0 and tail["cleared_after_s"] is None
        sim.step(60)
        assert sim.metrics.summary()["arrived"] == tail["arrived"]
        assert sim.metrics.crossed and not sim.metrics.skipped_internal
    assert sim.proc.poll() == 0


def test_summary_rejects_missing_runs():
    with pytest.raises(ValueError):
        list(aggregate([]))


def test_summary_weighting_and_corrupt_direction():
    # Five synthetic, completely served cases per preset, with known sample SD.
    rows = []
    for name in presets():
        for n, seed in enumerate(SEEDS, 1):
            side = dict(scheduled=n, due=n, future=0, departed=n, pending=0, active=0,
                        arrived=n, crossed=n, unaccounted=0, stopped_vehicle_s=n,
                        pending_delay_s=0, inserted_delay_s=0, inclusive_delay_s=n)
            rows.append(dict(scenario=name, seed=seed, parameters=load(name, seed=seed),
                             seconds=900, wall_s=n, startup_s=1, drainage=None,
                             total={k: 4 * x for k, x in side.items()},
                             directions={s: side.copy() for s in scene.SIDES}))
    first = list(aggregate(rows))[0]
    assert first["scheduled_mean"] == 12
    assert first["scheduled_sd"] == round(math.sqrt(40), 5)
    rows[0]["directions"]["west"]["inclusive_delay_s"] += 1
    with pytest.raises(ValueError, match="Directional mismatch"):
        list(aggregate(rows))
