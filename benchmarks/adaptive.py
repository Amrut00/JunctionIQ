"""Phase 3.3 matched evaluation and prespecified component removals."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from pathlib import Path
import xml.etree.ElementTree as ET

from benchmarks.actuated import Cyclic, comparison, differences, run, save
from junctioniq.controllers.actuated import VehicleActuated
from junctioniq.controllers.adaptive import Adaptive, AdaptiveConfig
from junctioniq.simulation.actuated import PROFILES, profile

ABLATION = ("balanced", "heavy", "near_saturation", "directional_imbalance", "uturn_heavy")
MAIN = dict(native=None, cyclic=Cyclic, actuated=VehicleActuated, adaptive=Adaptive,
            initial=partial(Adaptive, AdaptiveConfig(recovery_cycles=0)))
VARIANTS = {
    "queue": AdaptiveConfig(1, 0, 0, 0, 0, 0),
    "delay": AdaptiveConfig(.65, .35, 0, 0, 0, 0),
    "bias": AdaptiveConfig(.65, .35, 0, .25, 0, 0),
}


def matched(case):
    name, seed, duration = case
    cfg, routes = profile(name, seed, duration)
    xml = ET.tostring(routes)
    arms = MAIN.copy()
    if name in ABLATION:
        arms.update({k: partial(Adaptive, v) for k, v in VARIANTS.items()})
    return [r for k, factory in arms.items() for r in run(cfg, xml, k, factory, extended=True)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--scenario", choices=PROFILES)
    args = parser.parse_args()
    out = Path("outputs/adaptive")
    out.mkdir(parents=True, exist_ok=True)
    profiles = [args.scenario] if args.scenario else PROFILES
    rows = []
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        for batch in pool.map(matched, [(n, seed, 900) for n in profiles for seed in (42, 123)]):
            rows.extend(batch)
            print(batch[0]["scenario"], batch[0]["seed"], len(batch)//5, "runs", flush=True)
    export(out, rows)


def export(out, rows):
    save(out/"metrics.csv", rows)
    for base in ("native", "actuated"):
        labels = (base, *(k for k in MAIN if k != base), *VARIANTS)
        save(out/f"differences_{base}.csv", differences(rows, base))
        save(out/f"comparison_{base}.csv", comparison(rows, labels))


if __name__ == "__main__":
    main()
