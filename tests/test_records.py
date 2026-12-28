import json
import pytest

from benchmarks.backend import server
from junctioniq.simulation.runner import Runner
from junctioniq.simulation.analytics import Settings
from junctioniq.simulation.four_way import vehicle
import xml.etree.ElementTree as ET


def test_completed_wait_and_simultaneous_peaks():
    with Runner(analytics=True, network="extended", duration=180) as r:
        lengths, maximum, continuous = [], 0, 0
        for _ in range(360):
            r.step()
            lengths.append(sum(x.queue for x in r.metrics.full.values()))
            continuous = max(continuous, max(r.analytics.monitor.previous.values(), default=0))
            maximum = max(maximum, max(r.metrics.wait.values(), default=0))
        report = r.analytics.records.report(r.analytics)
        g = report["intersection"]
        assert g["peak_queue"] == max(lengths) == report["summary"]["peak_queue"]
        assert g["peak_queue"] < sum(s["peak_queue"] for s in report["groups"]["approach"].values())
        assert g["peak_at_s"] == .5*(1+lengths.index(max(lengths)))
        assert g["mean_queue"] == sum(lengths)/360
        assert g["max_continuous"]["seconds"] == continuous
        assert g["max_cumulative"]["seconds"] == maximum
        r.step(600)
        assert not r.metrics.active
        g = r.analytics.group()
        assert g["max_current_s"] is None and g["max_continuous"]["seconds"] >= continuous
        assert r.analytics.inspect(g["max_cumulative"]["id"])["status"] == "arrived"
        assert r.analytics.records.series[-1]["crossed"] == g["crossed"]
        assert sum(x["share_pct"] for x in r.analytics.records.allocation().values()) == pytest.approx(100)
        r.reset()
        assert not r.analytics.records.series and not r.analytics.records.incidents
        assert r.analytics.group()["max_cumulative"] is None


def test_exposure_and_empty_approach():
    routes = ET.Element("routes")
    trip = vehicle("west", 2, "car", 0, "turn", "uturn")
    trip.set("departPos", "-25")
    routes.append(trip)
    with Runner(network="extended", routes=routes, analytics=Settings(wait_limits_s=(1,2), red_limit_s=1)) as r:
        r.step(120)
        a = r.analytics
        events = a.records.incidents
        assert len(events) == 3 and all(e["end_s"] is None for e in events)
        assert a.records.sides["south"]["max_red_s"] > 0
        assert a.records.sides["south"]["max_demand_red_s"] == 0
        assert a.records.sides["north"]["unused_s"] == 20
        args = dict(approach="west", lane="west_in_2", movement="uturn", type="car")
        assert a.group(**args)["peak_queue"] == 1
        assert a.group(movement="right")["peak_queue"] == 0
        assert a.group(lane="west_in_2")["occupancy"] > 0
        r.step(200)
        assert a.group(**args)["crossed"] == 1
        assert a.group(**args)["peak_queue"] == 1
        assert len(events) == 3 and all(e["end_s"] > e["start_s"] for e in events)
        assert a.records.sides["west"]["discharged"] == 1


def test_distinct_wait_populations():
    with Runner(scenario="heavy", network="extended", analytics=True) as r:
        r.step(600)
        g = r.analytics.group()
        assert g["max_cumulative"]["seconds"] > g["max_continuous"]["seconds"]
        assert g["max_continuous"]["seconds"] >= g["max_current_s"]
        assert g["max_cumulative"]["seconds"] == r.metrics.summary()["max_wait_s"]


def test_report_series_rejoin_and_stop():
    with server() as c:
        gen = c.post("initialize", 1, duration=2)["generation"]
        c.post("events", gen, op="inject", approach="west", value=10)
        for _ in range(2):
            c.post("step", gen)
        url = f"analytics/series?generation={gen}"
        first = c.request(url)["samples"]
        with c.connect() as ws:
            assert json.loads(ws.recv(timeout=5))["generation"] == gen
            for _ in range(2):
                c.post("step", gen)
        assert first + c.request(url+"&after=1")["samples"] == c.request(url)["samples"]
        path = f"analytics/report?generation={gen}"
        report = c.request(path)
        assert report["summary"] == c.request("analytics/summary")
        assert report["summary"]["scheduled"] >= 10
        assert report["events"] == c.request("simulation/events")
        assert report["summary"]["unaccounted"] == 0
        c.post("stop", gen)
        assert report == c.request(path)
        c.post("reset", gen)
        assert not c.request(f"analytics/series?generation={gen+1}")["samples"]
