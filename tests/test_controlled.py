from xml.etree.ElementTree import Element

import pytest
import traci.constants as tc

from benchmarks.safety import inputs, measure
from junctioniq.simulation.controlled import clearance
from junctioniq.simulation.four_way import vehicle
from junctioniq.simulation.runner import Runner


@pytest.mark.parametrize("lane,pos,expected", [(":center_1", 15, False), ("east_out_0", 11.9, False),
                                               ("east_out_0", 12, True), ("north_in_1", 75, True),
                                               ("east_out_0", float("nan"), None)])
def test_clearance(lane, pos, expected):
    rows = {"bus": {tc.VAR_LANE_ID: lane, tc.VAR_LANEPOSITION: pos, tc.VAR_LENGTH: 12}}
    assert clearance(rows, {"bus"}, {lane: 280}) is expected
    assert clearance(rows, {"bus", "missing"}, {lane: 280}) is None
    assert clearance(None, set(), {lane: 280}) is None


def test_long_and_frequent():
    assert measure("long", 42, 60)["handovers"] == 1
    assert measure("rapid", 42, 90)["rejected"] > 0


def test_controlled_reset_mismatch_and_countdown():
    with Runner(**inputs("heavy", 42, 90), analytics=True, mode="visual") as r:
        r.step(100)
        assert r.control.engine.now == r.time == 50
        assert r.visual["remaining_s"] is None and r.visual["mandatory_remaining_s"] == 4
        assert r.analytics.records.report(r.analytics)["controller"] == "script-heavy"
        previous = r.control.engine
        r.reset(seed=123, scenario="balanced")
        assert not r.control.engine.log and r.time == 0
        assert previous.controller is not r.control.engine.controller
        r.conn.trafficlight.setRedYellowGreenState("center", "G"*len(r.control.owners))
        with pytest.raises(RuntimeError, match="SIGNAL_MISMATCH"):
            r.step()
        assert r.control.engine.stage == "fault" and r.time == 0


def test_variable_green_cohorts():
    options = inputs("long", 42, 100)
    routes = Element("routes")
    for name, side, depart, pos in [("early", "east", 0, "-10"), ("late", "east", 60, "-220"),
                                     ("upstream", "east", 18, "-270")]:
        v = vehicle(side, 1, "car", depart, name)
        v.set("departPos", pos)
        routes.append(v)
    options["routes"] = Element("routes", {})
    options["routes"].extend(sorted(routes, key=lambda v: float(v.get("depart"))))
    with Runner(**options, analytics=True) as r:
        r.step(20)
        assert r.green_ended and r.time == 10
        r.step(18)
        assert r.control.engine.side == "east"
        r.step(24)
        equity = r.analytics.records.equity
        assert not r.green_ended and not equity.misses
        assert "early" in equity.entered
        assert "upstream" in equity.candidates
        r.step(82)
        assert not equity.misses and "late" not in equity.candidates


def test_stalled_bus_extends_real_all_red():
    with Runner(**inputs("long", 42, 60)) as r:
        e = r.control.engine
        while "bus" not in r.metrics.internal and r.time < 13:
            r.step()
        assert "bus" in r.metrics.internal
        # Test fixture only. Freeze the bus after it enters on yellow.
        r.conn.vehicle.setSpeed("bus", 0)
        while r.time < 21:
            r.step()
        assert e.stage == "waiting" and set(e.colors.values()) == {"red"}
        r.conn.vehicle.setSpeed("bus", -1)
        while e.stage == "waiting" and r.time < 40:
            r.step()
        assert e.stage == "green" and e.side == "east" and e.extra_s > 2
        assert "bus" not in r.metrics.internal
        assert r.conn.vehicle.getLanePosition("bus") >= r.conn.vehicle.getLength("bus")
        assert not r.metrics.collisions and not r.metrics.teleports


def test_absent_context_does_not_erase_demand(monkeypatch):
    with Runner(**inputs("long", 42, 60)) as r:
        r.step(5)
        e = r.control.engine
        assert "east" in e.service.demand
        monkeypatch.setattr(r.conn.junction, "getContextSubscriptionResults", lambda _: None)
        r.step()
        assert e.log[-1]["reason"] == "SENSOR_FAILURE"
        assert "east" in e.service.demand
