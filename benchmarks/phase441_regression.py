"""Verify the archived 650 development measurements without overwriting any files."""
import csv

from .congestion import BASE, OUT, PROFILES, evaluate


def regression():
    arms = (*BASE, "saturation")
    with (OUT/"primary_metrics.csv").open(newline="", encoding="utf8") as stream:
        expected = {(r["scenario"], int(r["seed"]), r["controller"], r["side"]): r
                    for r in csv.DictReader(stream) if r["controller"] in arms}
    assert len(expected) == 650
    for scenario in PROFILES:
        for seed in (42, 123):
            for row in evaluate((scenario, seed, arms))["metrics"]:
                key = scenario, seed, row["controller"], row["side"]
                for k, v in expected.pop(key).items():
                    if k not in ("engine_us", "policy_us", "controller_name", "controller_badges"):
                        assert v == ("" if row.get(k) is None else str(row[k])), (key, k, v, row.get(k))
        print(scenario, len(expected), "remaining", flush=True)
    assert not expected


if __name__ == "__main__":
    regression()
