"""Phase 4.4.2 validation. Reuse the checked historical runs without rewriting them."""
import argparse
from dataclasses import replace
import json
from pathlib import Path

from junctioniq.common.catalog import BEST, DELAY_S, NAMES, display, winner
from training.config import Config
from . import phase441 as previous
from .phase43 import BASE, PROFILES, export
from .phase43_report import read
from .phase441_report import (MEASURES, advantages, comparison_lines, load_cases, summarize,
                              verify_archived)

ROOT = Path("outputs/ddqn_phase442")
MODELS = {f"exact_{label}": ROOT/f"{label}-model.pt" for label in ("best", "final")}
ARMS = (*previous.ARMS, *MODELS)
METRICS = {**MEASURES, "throughput_vph": "Throughput (veh/h)", "collisions": "Collisions",
           "teleports": "Teleports", "uncleared": "Uncleared", "unaccounted": "Unaccounted"}
RANKED = {**{k: k for k in BASE}, "dqn": "best", "double_dqn": "double_best",
          "double_dqn_exact": "exact_best"}


def locate(name: str, seed: int, arm: str) -> Path:
    folder = ROOT/"cases" if arm in MODELS else previous.CASES
    return previous.case_path(name, seed, arm, folder)


def check_config() -> None:
    def config(root):
        return Config(**json.loads((root/"config.json").read_text(encoding="utf8")))

    prior, current = config(previous.ROOT), config(ROOT)
    if prior.exact or current != replace(prior, exact=True) or current.budget != 50000:
        raise ValueError("Expected only the exact discount switch")
    summary = json.loads((ROOT/"summary.json").read_text(encoding="utf8"))
    if summary["steps"] != current.budget or summary["workers"] != 4:
        raise ValueError("Incomplete training run")


def validate_archive(rows: list[dict]) -> None:
    historical = read(previous.ROOT, "matrix")
    expected = {(r["scenario"], int(r["seed"]), r["controller"], r["side"]): r for r in historical}
    reused = [r for r in rows if r["controller"] in previous.ARMS]
    count = len(PROFILES)*len(previous.SEEDS)*len(previous.ARMS)*5
    if len(expected) != count or len(historical) != count or len(reused) != count:
        raise ValueError("Incomplete historical matrix")
    verify_archived(reused, expected)


def report() -> None:
    results, decisions = load_cases(models={**previous.MODELS, **MODELS}, arms=ARMS, locate=locate)
    validate_archive(results)
    summary, deltas = summarize(results, references=("legal_hold", "double_best", "saturation"),
                                measures=METRICS)
    values = list(advantages(decisions))
    for name, rows in (("matrix", results), ("summary", summary.values()), ("differences", deltas),
                       ("decisions", decisions), ("advantages", values)):
        export(ROOT/(name+".csv"), list(rows))
    lines = comparison_lines(summary, values, results, ARMS, "ddqn_phase442.md", METRICS)
    (ROOT/"results.md").write_text("\n".join(lines)+"\n", encoding="utf8")
    scores = {}
    for key, arm in RANKED.items():
        scores[key] = summary["primary", "all", arm]["mean_inclusive_s"]
        print(display(key), f"{scores[key]:.6f}")
    if (set(scores) != set(NAMES) or winner(scores) != BEST
            or {k: round(v, 2) for k, v in scores.items()} != DELAY_S):
        raise ValueError("Review the published validation ranking against the measured results")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--resume", action="store_true")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--report-only", action="store_true")
    mode.add_argument("--evaluate-only", action="store_true")
    args = parser.parse_args()
    check_config()
    if not args.report_only:
        previous.study(MODELS, args.workers, args.resume, models=MODELS, directory=ROOT/"cases")
    if not args.evaluate_only:
        report()
