import xml.etree.ElementTree as ET

from junctioniq.simulation.runner import Runner


def test_reset_retains_variant():
    with Runner(network="extended", eligible=["car"]) as r:
        r.reset(scenario="heavy")
        assert len(r.mapping) == 16 and r.cfg["all_red"] == 6
        assert r.cfg["eligible"] == ["car"] and "auto" in r.cfg["mix"]
        r.reset(network="legacy")
        assert len(r.mapping) == 12 and r.cfg["all_red"] == 3
        r.reset(scenario="low")
        assert "auto" not in r.cfg["mix"]


def test_insert_before_pending_events():
    with Runner(network="extended", runtime=True) as r:
        r.runtime.record("inject", "east", 3, 50)
        r.runtime.record("rate", "north", 0, 50)
        r.runtime.record("rate", "north", 600, 50)
        r.step(20)
        r.pause_arrivals("north")
        r.resume_arrivals("north")
        r.trigger_surge("north", 2, 60)
        r.inject_vehicles("west", 2)
        log = r.runtime.log
        assert [v["value"] for v in log] == [0, 0, 2, 2, 3, 0, 600]
        with Runner(network="extended", events=log) as b:
            assert ET.tostring(r.runtime.replay_routes()) == ET.tostring(b.runtime.replay_routes())
            assert r.step(180) == b.step(200)
            assert r.metrics.summary() == b.metrics.summary()
            assert sum(v.startswith("inject_") for v in b.metrics.inserted) == 5
