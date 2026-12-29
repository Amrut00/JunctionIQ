from types import SimpleNamespace as NS
from urllib.error import HTTPError

import pytest
import traci.constants as tc

from benchmarks.backend import server
from junctioniq.simulation.analytics import Settings
from junctioniq.simulation.equity import Equity
from junctioniq.simulation.four_way import SIDES
from junctioniq.simulation.runner import Runner


def test_creeping_and_green_cohorts():
    cfg = Settings(pending_limit=1)
    e = Equity(cfg)
    lane = "north_in_0"
    m = NS(origin=dict.fromkeys(["early", "late", "pending"], "north"),
           pending={"pending"}, observer=NS(lengths={lane: 280}), wait={},
           inserted={"early": 0, "late": 2}, delay={"early": 0, "late": 2},
           schedule={"pending": 0}, time=0)
    a = NS(m=m, r=NS(distance=100, dt=.5, cfg={"green": 2}), lanes={lane: {"occupancy": .8}},
           meta={v: dict(approach="north", type="car", lane=lane, movement="left")
                 for v in m.inserted})
    sides = {s: dict(demand_red_s=91 if s == "north" else 0) for s in SIDES}

    def sample(green, stopped, continuous, pos=40, *, end=False):
        m.time += .5
        a.rows = {v: {tc.VAR_LANE_ID: lane, tc.VAR_LANEPOSITION: pos,
                      tc.VAR_WAITING_TIME: continuous} for v in m.inserted if m.inserted[v] < m.time}
        m.wait = dict.fromkeys(a.rows, stopped)
        a.r.green_ended = end
        e.update(a, NS(green=green), sides)

    sample(None, 120, 61)
    assert not e.crossings
    sample("north", 120.5, 61.5)
    sample("north", 120.5, 0)
    sample("north", 180.5, 60)
    sample("north", 181, 60.5, end=True)
    sample(None, 181, 0, 220)
    assert e.misses == {"early": 1}
    for _ in range(2):
        sample("north", 301, 1, 230, end=True)
        sample(None, 301, 0, 240)
    r = e.report(m)
    assert r["missed"]["total"] == dict(two=2, three=1, maximum=3, zone=4, upstream=1)
    assert r["missed"]["north"] == r["missed"]["total"]
    assert r["cumulative"] == {"120": 2, "180": 2, "300": 2}
    assert [x["time_s"] for x in e.crossings if x["id"] == "early"] == [1, 2, 3.5]
    assert all(x["lane"] == lane for x in e.crossings)
    assert r["pending"]["north"] == dict(current=1, peak=1, vehicle_s=5)
    assert r["pending_trips"][0]["elapsed_s"] == 5
    assert r["insertion"]["max_s"] == 2
    assert r["residence"] == dict(count=2, mean_s=4, p95_s=4.9, max_s=5)
    assert r["completed_residence"]["mean_s"] is None
    assert len(r["warnings"]) == 7
    assert {x["start_s"] for x in r["warnings"] if not x["vehicle"]} == {.5}
    m.pending.clear()
    a.rows = {"early": {tc.VAR_LANE_ID: ":junction", tc.VAR_WAITING_TIME: 0}}
    m.time = 5.5
    e.update(a, NS(green=None), sides)
    assert e.report(m)["completed_zone"]["mean_s"] == 2.5
    assert not any(x["reason"] == "Pending backlog" for x in e.alerts.values())


def test_pending_horizon_and_accounting():
    with Runner(network="extended", analytics=True, runtime=True, duration=60) as r:
        r.runtime.record(op="inject", approach="west", value=100)
        r.step(120)
        e = r.analytics.records.report(r.analytics)["equity"]
        p = e["pending"]["total"]
        assert p["peak"] >= p["current"] == len(r.metrics.pending) > 0
        assert p["vehicle_s"] == sum(r.metrics.delay.values()) + sum(
            t["elapsed_s"] for t in e["pending_trips"])
        assert e["completed_residence"]["count"] == len(r.metrics.internal | r.metrics.crossed)
        assert e["residence"]["count"] == len(r.metrics.inserted)
        assert e["insertion"]["mean_s"] == r.metrics.summary()["mean_delay_s"]


def test_views_and_stale_generation():
    with server() as c:
        g = c.post("initialize", 1, duration=1)["generation"]
        path = f"analytics/view?generation={g}&dimension=approach"
        assert c.request(path)["time_s"] == 0
        c.post("step", g)
        assert c.post("step", g)["state"] == "finished"
        view = c.request(path)
        assert view["time_s"] == 1 and "incidents" not in view
        assert view["groups"]["approach"] == c.request(f"analytics/report?generation={g}")["groups"]["approach"]
        c.post("reset", g)
        with pytest.raises(HTTPError) as exc:
            c.request(path)
        assert exc.value.code == 409
        assert not c.request(f"analytics/view?generation={g+1}&dimension=fairness")["equity"]["warnings"]


@pytest.mark.parametrize("cfg", [Settings(storage_ratio=1.1), Settings(cumulative_s=(1,1)),
                                 Settings(pending_limit=0), Settings(missed_limit=-1)])
def test_invalid_thresholds(cfg):
    with pytest.raises(ValueError):
        cfg.check(.5, .1)
