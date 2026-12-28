from collections import Counter
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import xml.etree.ElementTree as ET

import pytest

from benchmarks.extended import audit
from junctioniq.simulation import four_way as scene
from junctioniq.simulation.analytics import Monitor, Settings
from junctioniq.simulation.demand import ELIGIBLE, load
from junctioniq.simulation.runner import Runner


def test_extended_geometry_and_control():
    with Runner(network="extended") as r:
        road = r.geometry
        json.dumps(road, allow_nan=False)
        assert len(r.mapping) == len(road["movements"]) == 16
        assert len(road["stop_segments"]) == 12
        phases = r.net.findall("tlLogic/phase")
        assert sum(int(p.get("duration")) for p in phases) == 116
        for i, phase in enumerate(phases):
            for key, idx in r.mapping.items():
                expected = "Gyr"[i%3] if key[0] == scene.SIDES[i//3] + "_in" else "r"
                assert phase.get("state")[idx] == expected
        for item in road["movements"]:
            if item["turn"] != "uturn":
                continue
            name = item["from"] + "_2"
            source = road["lanes"][name]
            assert len(source["permitted"]) == 2 and item["toLane"] == "0"
            dx, dy = source["direction"]
            x, y = source["shape"][-1]
            assert (dx*(y-300) - dy*(x-300))/279.5 == pytest.approx(1.75)
            points = [p for link in item["internal"] for p in road["lanes"][link]["shape"]]
            assert points[0] == (x,y)
            assert points[-1] == road["lanes"][item["to"] + "_0"]["shape"][0]
            assert all(max(abs(a-300),abs(b-300)) <= 20.5 for a,b in points)
        r.reset(scenario="balanced", network="legacy")
        assert len(r.mapping) == 12


def test_shared_indices_and_conflicts():
    with Runner(network="extended") as r:
        net = r.net
        for c in net.findall("connection"):
            if c.get("tl"):
                c.set("linkIndex", str(scene.SIDES.index(c.get("from")[:-3])))
        assert len(set(scene.movement_links(net, True).values())) == 4
        net.find("connection[@from='east_in']").set("linkIndex","0")
        with pytest.raises(ValueError):
            scene.movement_links(net, True)


def test_shared_lane_and_clearance():
    routes = ET.Element("routes")
    for i, kind in enumerate(ELIGIBLE):
        for j, side in enumerate(scene.SIDES):
            # Queue a right and two U-turns in the same lane, plus simultaneous left/through.
            for n, turn in enumerate(("left", "straight", "uturn", "right", "uturn")):
                t = 116*i + 29*j + (0, 0, 0, 2, 14)[n]
                v = scene.vehicle(side, min(n,2), kind, t, f"{side}_{kind}_{n}", turn)
                v.set("departPos", "-25")
                routes.append(v)
    result = audit(("controlled", 42, 6), routes)
    assert result["arrived900"] == result["crossed"] == 60
    assert result["u_completed"] == 24
    assert all(result[k+"_u"] == 8 for k in ELIGIBLE)
    assert 0 < result["max_u_mps"] < 6
    assert not any(result[k] for k in ("red","residual","collisions","teleports","braking"))


def test_turns_and_types():
    cfg = load(network="extended")
    routes = scene.demand(cfg)
    assert ET.tostring(routes) == ET.tostring(scene.demand(cfg))
    assert {v.get("type") for v in routes} == set(cfg["mix"])
    assert sum(v.get("type") == "auto" for v in routes) > 0
    for v in routes:
        a, b = v[0].get("edges").split()
        if a[:-3] == b[:-4]:
            assert v.get("type") in ELIGIBLE and v.get("departLane") == "2"
    with pytest.raises(ValueError):
        load(network="extended", turns=dict(left=0, straight=0, right=0, uturn=1))
    with pytest.raises(ValueError):
        load(turns=cfg["turns"])
    with pytest.raises(ValueError):
        load(network="extended", eligible=["truck"])
    no_turns = load(network="extended", eligible=[], turns=dict(left=.2, straight=.6, right=.2, uturn=0))
    assert all(v[0].get("edges").split()[0][:-3] != v[0].get("edges").split()[1][:-4]
               for v in scene.demand(no_turns))


@pytest.mark.parametrize("kind", ["bus", "truck"])
def test_prohibited_schedule(kind):
    routes = ET.Element("routes")
    routes.append(scene.vehicle("west", 2, kind, 0, "bad", "uturn"))
    r = Runner(routes=routes, network="extended")
    with pytest.raises(ValueError):
        r.start()
    assert r.tmp is None


def test_jitter_and_incident_boundaries():
    mon = Monitor(Settings(excessive_s=(1, 2, 3)), .5, .1)
    for speed, wait in [(0,0),(0,0),(3,0),(0,.5),(.11,0),(0,.5),(0,1),(0,1.5),
                        (.14,0),(0,.5),(0,1),(2,0),(0,.5),(0,1)]:
        mon.update("id", speed, wait)
    assert mon.stops["id"] == 2
    assert mon.incidents[1]["id"] == 3 and mon.exposure[1]["id"] == 2


def test_analytics_independent_outputs():
    with TemporaryDirectory() as tmp:
        with Runner(network="extended", mode="visual", analytics=Settings(retain_s=5),
                    scenario="heavy", output_dir=tmp) as r:
            r.step(300)
            a = r.analytics
            assert len(a.history) == 5 and a.history[0]["time_s"] == 146
            assert a.inspect("invalid") is None
            crossing = next(iter(r.metrics.internal))
            assert a.inspect(crossing)["status"] == "crossing"
            arrived = next(iter(r.metrics.travel))
            assert a.inspect(arrived)["status"] == "arrived"
            json.dumps([a.dashboard(crossing), a.charts(), a.fairness()], allow_nan=False)
            assert not {"destination","movement","type"} & set(json.loads(r.observation.to_json()))
            for dim in ("lane","approach","movement","type"):
                groups = a.groups(dim)
                for field in ("active","incoming","crossed","queue","stops","stopped_vehicle_s"):
                    assert sum(g[field] for g in groups.values()) == a.group()[field]
            assert a.group(movement="uturn", type="truck")["inserted"] == 0
            records = a.groups("lane")
            completed = a.completed.copy()
            total = r.metrics.summary()
        root = Path(tmp)
        last = ET.parse(root / "summary.xml").getroot()[-1]
        assert total["active"] == int(last.get("running"))
        assert total["pending"] == int(last.get("waiting"))
        for trip in ET.parse(root / "trips.xml").getroot():
            assert r.metrics.wait[trip.get("id")] == float(trip.get("waitingTime"))
        incoming, exits = {}, {}
        for frame in ET.parse(root / "tracks.xml").getroot():
            for v in frame:
                key, lane = v.get("id"), v.get("lane")
                if "_in_" in lane:
                    incoming[key] = lane
                if "_out_" in lane:
                    exits[key] = incoming[key]
        assert set(completed) == set(exits)
        assert Counter(exits.values()) == Counter({k:g["crossed"] for k,g in records.items()})


def test_isolated_stop_and_persistent_queue():
    import traci.constants as tc
    with Runner(analytics=True, multiplier=0) as r:
        a = r.analytics
        lane = "north_in_0"
        def row(front):
            return {tc.VAR_LANE_ID: lane, tc.VAR_LANEPOSITION: 279.5-front,
                    tc.VAR_SPEED: 0, tc.VAR_LENGTH: 5}
        a.rows = {"one": row(270)}
        for _ in range(12):
            assert not a.heat()[lane]["spillback"]
        a.rows = {str(i): row(i*7) for i in range(39)}
        for _ in range(9):
            assert not a.heat()[lane]["spillback"]
        assert a.heat()[lane]["spillback"]
        r.step(3)
        r.reset()
        assert not r.analytics.history and r.analytics.fairness()["mean_gap_s"] is None


def test_runtime_replay_pending_and_restoration():
    opts = dict(network="extended", runtime=True, analytics=True)
    with Runner(**opts) as a:
        a.step(60)
        existing = a.metrics.active.copy()
        original = a.metrics.schedule.copy()
        a.inject_vehicles("west", 15)
        a.trigger_surge("north", 2.5, 60)
        a.trigger_surge("north", 2, 30)
        a.set_arrival_rate("east", 600)
        a.pause_arrivals("south")
        assert existing == a.metrics.active
        for vid,t in original.items():
            if vid.startswith("north") and t >= 90:
                assert a.metrics.schedule[vid] == t
        assert not any(t >= 30 and v.startswith("south") for v,t in a.metrics.schedule.items())
        a.step()
        pending = a.metrics.pending.copy()
        assert pending and a.analytics.inspect(next(iter(pending)))["status"] == "pending"
        a.pause_arrivals("west")
        assert pending <= set(a.metrics.schedule)
        log = json.loads(json.dumps(a.runtime.log))
        with Runner(**opts, events=log) as b:
            assert ET.tostring(a.runtime.replay_routes()) == ET.tostring(b.runtime.replay_routes())
            b.step(61)
            assert b.observation == a.observation
            assert a.step(180) == b.step(180)
            assert a.metrics.summary() == b.metrics.summary()
            assert not a.metrics.summary()["unaccounted"]
        with pytest.raises(ValueError):
            a.inject_vehicles("north", -1)
        with pytest.raises(ValueError):
            a.trigger_surge("east", float("nan"), 30)
        with pytest.raises(ValueError):
            a.set_arrival_rate("bad", 30)
    assert a.proc.poll() == b.proc.poll() == 0


def test_future_runtime_injection():
    routes = ET.Element("routes")
    routes.append(scene.vehicle("north", 1, "car", 0.2, "off_grid"))
    with pytest.raises(ValueError, match="step grid"):
        Runner(runtime=True, routes=routes).start()
    with Runner(multiplier=0, events=[dict(op="inject", approach="north", value=2, time_s=50)]) as r:
        r.step(100)
        assert not r.done and not r.metrics.inserted
        r.step(30)
        assert len(r.metrics.inserted) == 2


def test_runtime_matched_static_and_injection():
    with Runner(network="extended") as static, Runner(network="extended", runtime=True) as rolling:
        assert static.step(200) == rolling.step(200)
        assert static.metrics.summary() == rolling.metrics.summary()
        rolling.trigger_surge("north", 2, 50)
        plan = rolling.metrics.schedule.copy()
        rolling.inject_vehicles("north", 8)
        assert plan.items() <= rolling.metrics.schedule.items()
        assert len(rolling.metrics.schedule) == len(plan) + 8
        rolling.step()
        assert sum(k.startswith("inject_") for k in rolling.metrics.pending |
                   rolling.metrics.active) == 8


def test_conditioned_distribution_and_static_schema():
    turns = dict(left=0, straight=0, right=.01, uturn=.99)
    cfg = load(network="extended", turns=turns, eligible=["auto"])
    routes = scene.demand(cfg)
    for item in routes:
        origin, dest = item[0].get("edges").split()
        if origin[:-3] == dest[:-4]:
            assert item.get("type") == "auto"
        assert item.get("departLane") == "2"
    with Runner(network="extended", mode="visual", analytics=True) as r:
        assert r.visual["remaining_s"] == 20
        r.step(42)
        assert r.visual["signal"]["green"] is None
        assert r.visual["remaining_s"] == 2
        assert "remaining_s" not in r.observation.to_json()
        assert "history" not in r.analytics.dashboard()
