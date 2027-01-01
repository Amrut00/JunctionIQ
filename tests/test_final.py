"""Frozen evaluation contracts. No model or simulator required."""
from hashlib import sha256
import json

import numpy as np
import pytest

from benchmarks import final as study, final_report as report


def test_seed_clusters_and_direction_of_improvement():
    ref = np.full((20, 10), 100.)
    gaps = np.arange(20.)[:, None]
    estimate = report.contrast(ref, ref-gaps)
    draw = np.random.default_rng(5).choice(np.arange(20.), size=(10000, 20))
    expected = np.percentile(draw.mean(axis=1), [2.5, 97.5])
    np.testing.assert_allclose(estimate["seconds"], [9.5, *expected], atol=.0001)
    assert estimate["percent"] == estimate["seconds"]
    assert estimate["cases"] == [190, 10, 0]
    assert report.contrast(ref-gaps, ref)["scenarios"] == [0, 0, 10]
    with pytest.raises(ValueError):
        report.contrast(ref[:19], ref)


def test_single_legal_action_and_invalid_resume():
    cfg = {"name": "single", "seed": study.SEEDS[0]}
    xml = b"<routes />"
    rows = [dict(side=s, scheduled=0, due=0, departed=0, pending=0, crossed=0, unfinished=0,
                 pending_vehicle_s=0, stopped_vehicle_s=0, over_120=0, over_180=0, over_300=0,
                 missed=0, green_s=900 if i<2 else 0, transition_s=0, throughput_vph=0,
                 mean_inclusive_s=None) for i, s in enumerate(study.SIDES)]
    data = dict(key=study.ai.KEY, scenario="single", seed=cfg["seed"], seconds=900, rows=rows,
                bins=[0]*6, model=study.ai.SHA, hash=sha256(xml).hexdigest(), us=[])
    study.verify(data, cfg, xml, study.ai.KEY)
    for patch in (dict(seed=42), dict(hash="changed"), dict(model="another"), dict(rows=rows[:-1]),
                  dict(seconds=899), dict(us=[-1])):
        with pytest.raises(ValueError):
            study.verify(data | patch, cfg, xml, study.ai.KEY)
    rows[1]["crossed"] = 1
    with pytest.raises(ValueError):
        study.verify(data, cfg, xml, study.ai.KEY)


def test_published_panel_without_raw_artifacts():
    result = json.loads((report.OUT/"final_summary.json").read_text())
    assert result["seeds"] == list(range(513701, 513721))
    assert result["checkpoint"] == study.ai.SHA
    assert result["arms"] == list(study.ARMS)
    assert list(result["groups"]) == ["primary", *study.PROFILES]
    assert len(report.PRIMARY) == 10 and min(study.SEEDS) > 20999
    hashes = "".join(sha256(xml).hexdigest() for _, xml in study.panel() for _ in study.ARMS)
    assert sha256(hashes.encode()).hexdigest() == result["panel_sha256"]
    for i, arm in enumerate(result["groups"]["primary"]):
        parts = [result["groups"][p][i] for p in report.PRIMARY]
        assert len(arm["rows"]) == 5
        assert arm["flags"] == [sum(p["flags"][j] for p in parts) for j in range(len(study.FLAGS))]
        assert arm["flags"] == [int(i == 0 and k == "uncleared") for k in study.FLAGS]
        assert sum(arm["bins"]) == sum(sum(p["bins"]) for p in parts)
        assert arm["rows"][0][0] == pytest.approx(np.mean([p["rows"][0][0] for p in parts]), abs=1e-5)
    for k, c in result["comparisons"].items():
        arms = result["groups"]["primary"]
        delta = arms[study.ARMS.index(k)]["rows"][0][0]-arms[-1]["rows"][0][0]
        assert c["seconds"][0] == pytest.approx(delta, abs=.0001)
        assert sum(c["cases"]) == 200 and sum(c["scenarios"]) == 10
