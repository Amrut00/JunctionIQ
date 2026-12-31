import json
from time import sleep
import sys

import pytest

from benchmarks.backend import server
from junctioniq.api import qualified as ai
from junctioniq.api.research import Pair
from test_backend import rejected

requires_model = pytest.mark.skipif(not ai.FILE.exists(), reason="Optional B-123 unavailable")


def test_disabled_ai_does_not_replace_running_controller(tmp_path, monkeypatch):
    checkpoint = tmp_path/"best.pt"
    monkeypatch.setattr(ai, "FILE", checkpoint)
    with server() as c:
        entry = c.request("scenarios")["controllers"][-1]
        assert not entry["live"] and "Missing" in entry["unavailable"]
        rejected(422, c.post, "initialize", 1, controller=ai.KEY)
        assert c.request("simulation/status")["controller"] == "native"
        assert c.request("benchmarks")["qualification"] == ai.QUALIFICATION
    for size in (100, 500565):
        checkpoint.write_bytes(bytes(size))
        with pytest.raises(ai.Unavailable):
            Pair().start("heavy", 42, 60, ai.KEY, "native")


@requires_model
def test_optional_dependencies(monkeypatch):
    monkeypatch.setattr(ai, "_cached", None)
    monkeypatch.setitem(sys.modules, "training.imitation", None)
    assert "PyTorch" in ai.catalog()[-1]["unavailable"]


@requires_model
@pytest.mark.parametrize("other", ["native", "saturation", "adaptive", "actuated", "cyclic"])
def test_ai_pair(other):
    pytest.importorskip("torch")
    pair = Pair()
    try:
        packet = json.loads(pair.start("heavy", 42, 60, ai.KEY, other))
        children = [r.proc for _, r, _, _ in pair.arms]
        first = pair.arms[0][1].control.engine.controller.policy
        second = ai.LiveStudent().policy
        assert first.model is second.model and first.encoder is not second.encoder
        for _ in range(120):
            frame = json.loads(pair.snapshot())
            assert frame["hash"] == packet["hash"]
            assert all(a["time_s"] == frame["time_s"] for a in frame["arms"])
        assert first.latencies and not second.latencies and frame["finished"]
    finally:
        pair.close()
    assert all(p.poll() == 0 for p in children)


@requires_model
def test_live_ai_controls_and_history():
    pytest.importorskip("torch")
    with server() as c:
        gen = c.post("initialize", 1, controller=ai.KEY, scenario="heavy")["generation"]
        c.post("events", gen, op="inject", approach="east", value=2)
        c.post("events", gen, op="surge", approach="south", value=2, duration_s=30)
        c.post("speed", gen, speed=20)
        c.post("start", gen)
        sleep(1.5)
        now = c.post("pause", gen)["time_s"]
        assert now >= 10 and c.post("pause", gen)["time_s"] == now
        c.post("resume", gen)
        sleep(.3)
        assert c.post("pause", gen)["time_s"] > now
        report = c.request(f"analytics/report?generation={gen}")
        assert report["badges"] == ["Recommended AI"]
        history = c.request(f"analytics/decisions?generation={gen}&limit=100")["rows"]
        scored = [d["policy"] for d in history if d.get("policy", {}).get("logits")]
        assert scored and scored[0]["latency_us"] > 0
        assert scored[0] in [d.get("policy") for d in report["control"]["decisions"]]
        for p in scored:
            legal = p["legal"]
            assert [x is not None for x in p["logits"]] == [legal[0], any(legal[1:]), *legal[1:]]
        assert c.post("reset", gen)["time_s"] == 0
        assert c.post("initialize", gen+1, controller="native")["controller"] == "native"
