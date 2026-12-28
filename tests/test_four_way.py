import math
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest

from junctioniq.simulation import four_way as scene
from junctioniq.simulation.validate import TYPES_FILE, controlled, replay

DIRECTIONS = {"north": (0, 1), "east": (1, 0), "south": (0, -1), "west": (-1, 0)}


@pytest.fixture(scope="module")
def network():
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "test.net.xml"
        scene.build_network(scene.settings(), path)
        yield path


def test_geometry(network):
    net = ET.parse(network)
    assert net.getroot().get("lefthand") == "true"
    assert [j.get("id") for j in net.findall("junction") if j.get("type").startswith(
        "traffic_light")] == ["center"]
    edges = {e.get("id"): e for e in net.findall("edge") if not e.get("function")}
    assert len(edges) == 8
    for side, (dx, dy) in DIRECTIONS.items():
        for suffix, sign in (("in", -1), ("out", 1)):
            edge = edges[f"{side}_{suffix}"]
            assert edge.get("from") == (side if sign == -1 else "center")
            assert edge.get("to") == ("center" if sign == -1 else side)
            lanes = edge.findall("lane")
            assert len(lanes) == 3
            for i, lane in enumerate(lanes):
                assert int(lane.get("index")) == i
                assert float(lane.get("width")) == 3.5
                assert float(lane.get("speed")) * 3.6 == pytest.approx(50, abs=0.01)
                assert float(lane.get("length")) == pytest.approx(279.5)
                start, end = [tuple(map(float, p.split(","))) for p in lane.get("shape").split()]
                for x, y in (start, end):
                    # Signed distance to the left of the travel vector.
                    assert sign * (dx * (y - 300) - dy * (x - 300)) == 8.75 - 3.5 * i
                assert (end[0] - start[0], end[1] - start[1]) == (
                    sign * dx * 279.5, sign * dy * 279.5)


def test_connections(network):
    net = ET.parse(network)
    conns = [c for c in net.findall("connection") if not c.get("from").startswith(":")]
    assert len(conns) == 12
    assert len(scene.links(net.getroot())) == 12
    for c in conns:
        origin, dest = c.get("from"), c.get("to")
        assert origin.endswith("_in") and dest.endswith("_out")
        assert origin[:-3] != dest[:-4]
        dx, dy = DIRECTIONS[origin[:-3]]
        ex, ey = DIRECTIONS[dest[:-4]]
        cross = dy * ex - dx * ey
        lane = 1 - cross
        assert c.get("fromLane") == c.get("toLane") == str(lane)
        assert c.get("dir") == "lsr"[lane]
        assert c.get("via").startswith(":center_")
        assert net.find(f".//lane[@id='{c.get('via')}']") is not None


def test_signals(network):
    net = ET.parse(network)
    logic, = net.findall("tlLogic")
    assert (logic.get("id"), logic.get("type"), logic.get("offset")) == ("center", "static", "0")
    phases = logic.findall("phase")
    assert len(phases) == 12
    assert sum(float(p.get("duration")) for p in phases) == 104
    for index, phase in enumerate(phases):
        side = tuple(DIRECTIONS)[index // 3]
        assert float(phase.get("duration")) == (20, 3, 3)[index % 3]
        state = phase.get("state")
        assert len(state) == 12
        for (edge, _), link in scene.links(net.getroot()).items():
            assert state[link] == ("Gyr"[index % 3] if edge == side + "_in" else "r")


def test_types():
    types = ET.parse(TYPES_FILE).getroot()
    assert len(types) == len({v.get("color") for v in types}) == 4
    assert {v.get("id"): v.get("vClass") for v in types} == {
        "car": "passenger", "motorcycle": "motorcycle", "truck": "truck", "bus": "bus"}
    for v in types:
        assert v.get("guiShape")
        assert float(v.get("width")) < 3.5
        assert float(v.get("maxSpeed")) <= 13.89
        for attr in ("accel", "decel", "length", "width", "minGap", "maxSpeed"):
            assert 0 < float(v.get(attr)) < math.inf


def test_reproducibility(network):
    cfg = scene.settings()
    routes = scene.demand(cfg)
    assert ET.tostring(routes) == ET.tostring(scene.demand(cfg))
    assert ET.tostring(routes) != ET.tostring(scene.demand(dict(cfg, seed=123)))
    times = [float(v.get("depart")) for v in routes]
    assert times == sorted(times) and min(times) >= 0 and max(times) < 900
    assert len(routes) == len({v.get("id") for v in routes})
    assert {v.get("type") for v in routes} == set(scene.TYPES)
    valid = {(c.get("from"), c.get("to"), c.get("fromLane"))
             for c in ET.parse(network).findall("connection") if c.get("tl")}
    assert {(*v.find("route").get("edges").split(), v.get("departLane")) for v in routes} == valid


@pytest.mark.parametrize("change", [
    {"duration": 0}, {"rate_per_hour": -1}, {"seed": 2**31}, {"seed": True},
    {"mix": {}}, {"turns": {"left": -1, "straight": 1, "right": 1}},
    {"green": 0}, {"yellow": 0}, {"all_red": 0}, {"rate_per_hour": math.nan},
])
def test_bad_settings(change):
    with pytest.raises(ValueError):
        scene.demand(scene.settings() | change)


def test_heavy_vehicle_crossings_and_shutdown(network, monkeypatch):
    children = []
    popen = subprocess.Popen

    def record(*args, **kwargs):
        proc = popen(*args, **kwargs)
        children.append(proc)
        return proc

    monkeypatch.setattr(subprocess, "Popen", record)
    cfg = scene.settings()
    routes = controlled(cfg)
    report = replay(cfg, network, routes, 350, tracks=True)
    assert report["arrived"] == 24 and report["remaining"] == 0
    proc, = children
    assert proc.poll() == 0


def test_balanced_drain(network):
    cfg = scene.settings()
    routes = scene.demand(cfg)
    horizon = replay(cfg, network, routes, cfg["duration"])
    assert horizon["remaining"] == horizon["waiting"] + horizon["active"]
    assert replay(cfg, network, routes, cfg["duration"] + 300, tracks=True)["remaining"] == 0
