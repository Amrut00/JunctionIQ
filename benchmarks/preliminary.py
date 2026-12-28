"""Matched Phase 2.2.2 fixed-time evaluation and backend playback cost."""
from time import perf_counter
import json

from junctioniq.api.session import configuration
from junctioniq.simulation.runner import Runner


def measure(name):
    cfg = configuration(name, seed=42, duration=900)
    with Runner(scenario=cfg) as direct:
        direct.step(1800)
        expected = direct.metrics.summary()
    with Runner(scenario=cfg, analytics=True, mode="visual", runtime=True) as r:
        start = perf_counter()
        r.step(1800)
        wall_s = perf_counter() - start
        report = r.analytics.records.report(r.analytics)
        if report["summary"] != expected:
            raise AssertionError("Instrumentation changed episode totals")
        result = dict(name=name, wall_s=wall_s, **expected)
        g = report["intersection"]
        result.update(max_continuous=g["max_continuous"], max_cumulative=g["max_cumulative"],
                      stops=g["stops"], peaks=[v["peak_queue"] for v in report["groups"]["approach"].values()],
                      incidents=[sum(v["kind"] == "wait" and v["threshold_s"] == n
                                     for v in report["incidents"]) for n in (60, 90, 120)],
                      red_incidents=sum(v["kind"] == "red" for v in report["incidents"]),
                      max_red=max(v["max_demand_red_s"] for v in report["fairness"].values()),
                      utilization=report["utilization_pct"])
        if expected["crossed"] != dict(balanced=259, heavy=649, directional_imbalance=265,
                                       uturn_heavy=309)[name]:
            raise AssertionError("Baseline crossings changed")
        e = report["equity"]
        result.update(cumulative=e["cumulative"], missed=e["missed"]["total"],
                      residence=e["residence"], insertion=e["insertion"], backlog=e["pending"]["total"])
        for key, read in (("report", lambda: r.analytics.records.report(r.analytics)),
                          ("approaches", lambda: r.analytics.records.view(r.analytics, "approach"))):
            start = perf_counter()
            for _ in range(5):
                payload = json.dumps(read(), separators=(",", ":"), allow_nan=False)
            result[key+"_ms"] = (perf_counter()-start)*200
            result[key+"_bytes"] = len(payload.encode())
        print(json.dumps(result, allow_nan=False), flush=True)


if __name__ == "__main__":
    for preset in ("balanced", "heavy", "directional_imbalance", "uturn_heavy"):
        measure(preset)
