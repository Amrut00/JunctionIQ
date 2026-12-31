import json
from time import monotonic, sleep

import pytest
from websockets.sync.client import connect

from benchmarks.backend import server
from junctioniq.api.research import Pair, results, RESULTS
from junctioniq.controllers.registry import REGISTRY
from junctioniq.simulation.runner import Runner
from test_backend import receive, rejected


def test_controller_stream_reset_and_runtime():
    with server() as c:
        catalog = c.request("scenarios")["controllers"]
        assert [k["id"] for k in catalog if k["live"] and k["id"] != "expert_guided"] == [
            "native", "actuated", "adaptive", "saturation"]
        assert catalog[-1]["id"] == "expert_guided"
        assert catalog[-1]["live"] or catalog[-1]["unavailable"]
        gen = 1
        for body in [dict(controller="cyclic"), dict(controller="other"),
                     dict(controller="dqn"), dict(controller="double_dqn"), dict(controller="double_dqn_exact"),
                     dict(network="legacy", controller="actuated")]:
            rejected(422, c.post, "initialize", gen, **body)
        for key in ("native", "actuated", "adaptive", "saturation"):
            gen = c.post("initialize", gen, controller=key, duration=60, seed=123)["generation"]
            assert c.request("simulation/config")["controller"] == key
            for op, extra in [("inject", dict(value=2)), ("pause", {}), ("resume", {}),
                              ("rate", dict(value=900)), ("surge", dict(value=2, duration_s=10))]:
                c.post("events", gen, op=op, approach="east", **extra)
            c.post("events", gen, op="inject", approach="west", value=3, time_s=5)
            for _ in range(20):
                c.post("step", gen)
            with c.connect() as ws:
                assert receive(ws, "static")["data"]["config"]["controller"] == key
                a = receive(ws, "analytics")["data"]
                f = receive(ws)["data"]
                assert f["controller"] == a["controller"] == key
                if key != "native":
                    assert f["remaining_s"] is None and f["timing"]["minimum"] == 10
                    assert a["decisions"]["policy"]["time_s"] == 10
                    assert "north" in a["decisions"]["services"]
                else:
                    assert f["remaining_s"] == 10 and "services" not in a["decisions"]
            report = c.request(f"analytics/report?generation={gen}")
            assert report["controller_id"] == key
            if key == "saturation":
                assert report["control"]["timing"]["interval"] == 1
                assert a["decisions"]["policy"]["policy"]["mode"] in {"low", "moderate", "concentrated", "congested"}
            page = c.request(f"analytics/decisions?generation={gen}&limit=1")
            assert len(page["rows"]) == 1
            if key != "native":
                assert page["rows"][0]["time_s"] == report["control"]["decisions"][-1]["time_s"]
                assert page["more"]
            with Runner(network="extended", seed=123, duration=60, analytics=True,
                        events=c.request("simulation/events"), timing=REGISTRY[key].timing,
                        controller_factory=REGISTRY[key].factory) as r:
                r.step(20)
                assert report["summary"] == r.metrics.summary()
            status = c.post("reset", gen)
            rejected(409, c.request, f"analytics/decisions?generation={gen}")
            gen += 1
            assert status["controller"] == key and status["time_s"] == 0


@pytest.mark.parametrize("controller", ["adaptive", "saturation"])
def test_pair_matches_direct_and_closes(controller):
    pair = Pair()
    try:
        first = json.loads(pair.start("isolated", 42, 60, "native", controller))
        assert pair.arms[1][1].control.engine.cfg.interval == REGISTRY[controller].timing.interval
        children = [r.proc for _, r, _, _ in pair.arms]
        assert len({p.pid for p in children}) == 2
        for _ in range(120):
            result = json.loads(pair.snapshot())
        assert result["hash"] == first["hash"] and result["finished"]
        assert all(a["time_s"] == 60 for a in result["arms"])
        for key, r, trace, _ in pair.arms:
            arm = next(a for a in result["arms"] if a["controller"] == key)
            assert arm["metrics"]["total"]["crossed"] == r.metrics.summary()["crossed"]
            assert arm["metrics"]["west"]["pending_vehicle_s"] == trace.row(r, "west")["pending_vehicle_s"]
    finally:
        pair.close()
    assert all(p.poll() == 0 for p in children)


def test_cancel_does_not_affect_live_worker():
    from junctioniq.api.main import app
    with server() as c:
        pid = app.state.session.runner.proc.pid
        for _ in range(3):
            with connect(f"ws://{c.host}/compare", proxy=None) as ws:
                ws.send(json.dumps(dict(scenario="heavy", a="cyclic", b="actuated", duration=30)))
                assert json.loads(ws.recv(timeout=12))["seq"] == 0
                ws.send("step")
                assert json.loads(ws.recv(timeout=5))["time_s"] == .5
            until = monotonic()+10
            while app.state.pairs._value != 2 and monotonic() < until:
                sleep(.05)
            assert app.state.pairs._value == 2
        assert app.state.session.runner.proc.pid == pid and c.post("step", 1)["time_s"] == .5


def test_results_validation():
    from tempfile import TemporaryDirectory
    from pathlib import Path
    with TemporaryDirectory() as folder:
        path = Path(folder)/"metrics.csv"
        path.write_text("controller,scenario\nnative,wrong\n")
        with pytest.raises((KeyError, ValueError)):
            results(path)
    from junctioniq.api.research import STUDY
    if STUDY.exists():
        study = results(STUDY)
        heavy = next(r for r in study["rows"] if r["metric"] == "crossed"
                     and r["scenario"] == "heavy" and r["side"] == "total")
        assert heavy["saturation"] == 637.5 and heavy["adaptive"] == 603
    if RESULTS.exists():
        data = results(RESULTS)
        assert data["seeds"] == [42, 123]
        row = next(r for r in data["rows"] if r["metric"] == "crossed"
                   and r["scenario"] == "balanced" and r["side"] == "total")
        assert row["native"] == 285.5 and row["adaptive"] == 290.5


def test_live_diagnostics_boundaries_and_interventions():
    from junctioniq.api.diagnostics import Decisions, timing
    records = Decisions()
    with Runner(scenario="heavy", network="extended", mode="visual", duration=210,
                analytics=True, controller_factory=REGISTRY["actuated"].factory) as r:
        phases = set()
        for _ in range(420):
            r.step()
            records.sample(r)
            t = timing(r)
            sig = r.observation.signal
            phases.add(sig.stage.split("_")[-1])
            if sig.green:
                assert t["mandatory"] == max(0, 10-sig.green_s)
            else:
                assert t["mandatory"] == max(0, (6 if sig.stage == "all_red" else 3)-sig.elapsed_s)
            assert r.visual["remaining_s"] is None
        assert t["evaluation"] is None
        assert {"green", "yellow", "red"} <= phases
        assert records.state(r)["services"]["east"]["overrides"] == r.control.engine.service.history["east"].overrides
        for kind in ("safety", "fairness"):
            rows = records.page(kind, 0, 100)["rows"]
            assert len(rows) == r.control.engine.counts[kind]
        page = records.page("changes", 0, 3)
        older = records.page("changes", page["rows"][-1]["id"], 3)
        assert page["more"] and older["rows"][0]["id"] < page["rows"][-1]["id"]
        assert all(row["elapsed_s"] >= 10 for row in records.page("extensions", 0, 100)["rows"])


def test_pair_invalid_setup_and_partial_start_cleanup(monkeypatch):
    pair = Pair()
    with pytest.raises(ValueError):
        pair.start("balanced", 42, 30, "native", "native")
    start = Runner.start
    children = []

    def partial(r):
        if children:
            raise RuntimeError("Second runner failed")
        start(r)
        children.append(r.proc)
        return r

    monkeypatch.setattr(Runner, "start", partial)
    try:
        with pytest.raises(RuntimeError, match="Second runner failed"):
            pair.start("balanced", 42, 30, "native", "adaptive")
    finally:
        pair.close()
    assert children[0].poll() == 0
