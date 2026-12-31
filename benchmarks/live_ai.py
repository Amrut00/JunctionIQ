"""Replay Phase 4.4.6 against the actual dashboard session, including runtime demand."""
import asyncio
import json
from pathlib import Path
from statistics import fmean
from threading import Lock
from time import perf_counter
from unittest.mock import patch
from xml.etree import ElementTree as ET

from benchmarks import qualification as q
from junctioniq.api import qualified
from junctioniq.api.session import Session, configuration
from junctioniq.simulation.actuated import profile

CASES = ("balanced", "heavy", "directional_imbalance", "sudden_surge", "uturn_heavy", "isolated")


def audit(r):
    engine = r.control.engine
    return dict(events=[{k: v for k, v in e.items() if k not in ("controller", "policy")} for e in engine.log],
                transitions=list(engine.transitions), counts=dict(engine.counts),
                fairness=engine.service.history, peaks=r.metrics.peaks,
                checks=r.control.clearance_checks, uncleared=r.control.uncleared, fault=engine.fault)


async def main():
    start = perf_counter()
    q.initialize(Lock())
    session = Session()
    rows = []
    for name in CASES:
        cfg, routes = profile(name, 20020, 900)
        runners = []

        original = q.Runner

        def capture(**kwargs):
            runners.append(original(**kwargs))
            return runners[-1]

        with patch.object(q, "Runner", capture):
            direct = q.student_run(cfg, ET.tostring(routes), "I123")
        reference = audit(runners[0])
        try:
            session.initialize(configuration(name, 20020, 900), True, qualified.KEY)
            r = session.runner
            assert ET.tostring(r.runtime.replay_routes()) == ET.tostring(routes)
            trace = q.Trace(r)
            while r.time < 900:
                session.advance()
                trace.sample(r)
            live = audit(r)
            for key in reference:
                if live[key] != reference[key]:
                    if key == "events":
                        for a, b in zip(live[key], reference[key]):
                            if a != b:
                                raise AssertionError((name, a["time_s"], [k for k in a if a[k] != b[k]]))
                    raise AssertionError((name, key))
            for row in direct["rows"]:
                for key, value in trace.row(r, row["side"]).items():
                    if key in ("policy_us", "engine_us"):
                        continue
                    assert row[key] == value, (name, key, row[key], value)
            times = r.control.engine.controller.policy.latencies
            assert len(times) == len(direct["latency"])
            result = dict(direct["rows"][0], neural=len(times), live_us=fmean(times),
                          transitions=len(live["transitions"]))
            rows.append(result)
            print(name, len(times), result["live_us"], flush=True)
        finally:
            session.release()
        assert all(x.proc.poll() is not None for x in runners + [r])
    Path("outputs/live45.json").write_text(json.dumps(dict(seconds=perf_counter()-start, rows=rows), indent=2))


if __name__ == "__main__":
    asyncio.run(main())
