from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
from time import monotonic, sleep
from urllib.error import HTTPError

import pytest
from websockets.exceptions import InvalidStatus

from benchmarks.backend import server, measure
from junctioniq.api.main import app
from junctioniq.simulation.runner import Runner


def rejected(code, fn, *args, **kwargs):
    with pytest.raises(HTTPError) as err:
        fn(*args, **kwargs)
    assert err.value.code == code
    assert json.load(err.value)["error"]


def receive(ws, kind="frame"):
    while True:
        msg = json.loads(ws.recv(timeout=5))
        assert msg["version"] == "2.1"
        if msg["kind"] == kind:
            return msg


def test_session_stream_controls_and_cleanup():
    with server() as c:
        assert c.request("health")["worker_alive"]
        assert "heavy" in c.request("scenarios")["scenarios"]
        status = c.request("simulation/status")
        assert status["state"] == "paused" and status["time_s"] == 0
        gen = status["generation"]
        with c.connect() as a, c.connect() as b:
            for ws in (a, b):
                geometry = receive(ws, "static")["data"]["geometry"]
                assert len(geometry["movements"]) == 16
                assert receive(ws)["time_s"] == 0
            assert c.post("step", gen)["time_s"] == .5
            assert receive(a) == receive(b)
            with c.connect() as third:
                assert receive(third, "static")["generation"] == gen
                assert receive(third)["time_s"] == .5
            for speed in (.5, 1, 2, 5, 10, 20):
                assert c.post("speed", gen, speed=speed)["speed"] == speed
            c.post("start", gen)
            c.post("start", gen)
            rejected(409, c.post, "step", gen)
            sleep(.2)
            now = c.post("pause", gen)["time_s"]
            assert now > .5 and c.post("pause", gen)["time_s"] == now
            c.post("resume", gen)
            sleep(.1)
            assert c.post("pause", gen)["time_s"] > now
            new = c.post("initialize", gen, scenario="heavy", seed=123)
            assert new["generation"] == gen + 1 and new["seed"] == 123
            for ws in (a,b):
                msg = receive(ws, "static")
                assert msg["generation"] == gen+1 and msg["data"]["config"]["all_red"] == 6
                assert receive(ws)["time_s"] == 0
            rejected(409, c.post, "step", gen)
        gen += 1
        with ThreadPoolExecutor(4) as pool:
            times = list(pool.map(lambda _: c.post("step", gen)["time_s"], range(4)))
        assert sorted(times) == [.5, 1, 1.5, 2]
        assert c.post("stop", gen)["state"] == "stopped"
        rejected(409, c.post, "start", gen)
        assert c.post("restart", gen)["state"] == "running"
        assert c.post("reset", gen+1)["state"] == "paused"
        session = app.state.session
        proc, tmp = session.runner.proc, Path(session.runner.tmp.name)
    assert not session.thread.is_alive() and proc.poll() == 0 and not tmp.exists()


def test_events_analytics_and_errors():
    with server() as c:
        gen = c.request("simulation/status")["generation"]
        rejected(403, c.request, "health", headers={"Origin": "https://example.org"})
        with pytest.raises(InvalidStatus):
            c.connect(origin="https://example.org")
        rejected(422, c.post, "speed", gen, speed=3)
        rejected(422, c.post, "initialize", gen, scenario="unknown")
        rejected(422, c.post, "initialize", gen, duration=1.1)
        rejected(422, c.request, "analytics/group?lane=north_in_0&approach=east")
        rejected(404, c.request, "vehicles/unknown")
        for event in (dict(op="rate", value=6001), dict(op="inject", value=1.1),
                      dict(op="inject", value=101), dict(op="pause", time_s=.2),
                      dict(op="surge", value=10, duration_s=910)):
            rejected(422, c.post, "events", gen, approach="north", **event)
        c.post("events", gen, op="inject", approach="east", time_s=45, value=2)
        c.post("events", gen, op="rate", approach="north", value=3000)
        c.post("events", gen, op="pause", approach="north")
        c.post("events", gen, op="resume", approach="north")
        rejected(422, c.post, "events", gen, op="surge", approach="north", value=3, duration_s=10)
        c.post("events", gen, op="surge", approach="north", value=2, duration_s=10)
        c.post("events", gen, op="inject", approach="west", value=3)
        events = c.request("simulation/events")
        assert [e["op"] for e in events] == ["rate", "pause", "resume", "surge", "inject", "inject"]
        c.post("step", gen)
        c.post("step", gen)
        with c.connect() as ws:
            data = receive(ws, "analytics")["data"]
            frame = receive(ws)["data"]
        assert data == c.request("analytics")
        assert len(data["lanes"]) == 12 and len(data["types"]) == 5
        assert data["intersection"]["active"] == len(frame["vehicles"])
        assert sum(a["active"] for a in data["movements"].values()) == len(frame["vehicles"])
        assert c.request("analytics/history")["samples"][0]["time_s"] == 1
        vehicle = frame["vehicles"][0]
        assert c.request("vehicles/" + vehicle["id"])["movement"] == vehicle["movement"]
        path = "analytics/group?approach=north&lane=north_in_2&movement=uturn&type=car"
        with Runner(network="extended", analytics=True, events=events) as r:
            r.step(2)
            assert c.request(path) == r.analytics.group(approach="north", lane="north_in_2",
                                                       type="car", movement="uturn")
            assert c.request("analytics/summary") == r.metrics.summary()


def test_empty_horizon_and_matched_playback():
    with server() as c:
        gen = c.post("initialize", 1, scenario="low", duration=6)["generation"]
        for side in ("north", "south", "east", "west"):
            c.post("events", gen, op="pause", approach=side)
        c.post("events", gen, op="inject", approach="east", value=1, time_s=5)
        c.post("speed", gen, speed=20)
        with c.connect(max_queue=1, close_timeout=.5) as slow, c.connect() as ws:
            c.post("start", gen)
            while receive(ws)["data"]["state"] != "finished":
                pass
            assert c.request("analytics/summary")["departed"] == 1
            assert c.request("simulation/status")["time_s"] == 6
            rejected(409, c.post, "step", gen)
            assert receive(slow, "static")["generation"] == gen
        for speed in (5, 20):
            assert measure(c, "heavy", 10, speed)["duration"] == 10


def test_failure_recovery(monkeypatch):
    with monkeypatch.context() as patch:
        def fail(self):
            raise OSError("simulated startup failure")
        patch.setattr(Runner, "start", fail)
        with server() as c:
            assert c.request("simulation/status")["state"] == "error"
            rejected(503, c.post, "reset", 1)
    with server() as c:
        proc = app.state.session.runner.proc
        proc.kill()
        deadline = monotonic() + 5
        while c.request("simulation/status")["state"] != "error":
            assert monotonic() < deadline
            sleep(.05)
        assert c.post("reset", 1)["state"] == "paused"
