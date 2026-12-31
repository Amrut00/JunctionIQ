import csv
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest

from benchmarks.actuated import save
from junctioniq.common.catalog import NAMES, badges, display, validation, winner
from junctioniq.controllers.registry import REGISTRY


def test_labels_and_live_boundary():
    assert list(NAMES.values()) == ["V1 — Fixed Timer", "V2 — Smart Cyclic",
        "V3 — Traffic Responsive", "V4 — Adaptive Priority", "V5 — Congestion Aware",
        "AI V1 — DQN", "AI V2 — Double DQN"]
    assert set(REGISTRY) == set(NAMES) - {"dqn", "double_dqn"}
    assert {k for k, v in REGISTRY.items() if v.live} == {"native", "actuated", "adaptive", "saturation"}
    for k, entry in REGISTRY.items():
        item = entry.public(k)
        assert item["name"] == display(k) and item["badges"] == badges(k)
        if entry.factory:
            assert entry.factory().name == item["name"]
    assert badges("native") == ["Baseline"]
    assert badges("double_best") == ["Latest", "Experimental"]
    assert badges("dqn") == ["Experimental"]
    assert display("best") == "AI V1 — DQN (best)"
    assert display("double_final") == "AI V2 — Double DQN (final)"
    assert display("gap4") == "gap4"


def test_ranking_uses_measured_delay():
    rows = validation()["rows"]
    assert {r["id"] for r in rows} == set(NAMES)
    assert [r["id"] for r in rows if "Best Overall" in r["badges"]] == ["saturation"]
    assert min(rows, key=lambda r: r["delay_s"])["id"] == "saturation"
    assert winner({"native": 1, "saturation": 10}) == "native"
    for scores in ({}, {"a": float("nan")}, {"b": -1}):
        with pytest.raises(ValueError):
            winner(scores)


def test_csv_metadata_keeps_identifiers_and_measurements():
    row = dict(controller="double_best", reference="native", mean_inclusive_s=22.75)
    with TemporaryDirectory() as folder:
        path = Path(folder)/"study.csv"
        save(path, [row])
        with path.open(encoding="utf8") as stream:
            saved = next(csv.DictReader(stream))
    assert saved["controller"] == "double_best" and saved["reference"] == "native"
    assert saved["controller_name"] == "AI V2 — Double DQN (best)"
    assert saved["reference_name"] == "V1 — Fixed Timer"
    assert saved["reference_badges"] == "Baseline"
    assert saved["mean_inclusive_s"] == "22.75" and "controller_name" not in row
