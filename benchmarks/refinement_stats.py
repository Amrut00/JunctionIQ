"""Paired scenario-by-demand blocks. Initializations are nested replicates."""
import numpy as np

from benchmarks.refinement_panel import MODELS, REFINED, PRIMARY, SEEDS

FAMILIES = {"V1": ("native",), "V5": ("saturation",), "B": MODELS[:2], "C": MODELS[2:],
            "3.1-B": REFINED[:2], "3.1-C": REFINED[2:]}
STUDENTS = tuple(FAMILIES)[2:]
DELAY = "mean_inclusive_s"
WORST = "worst_direction_s"
FAIR = "fair_hour"


def cube(records, arms, metric, scenarios=PRIMARY, seeds=SEEDS):
    """Axes are demand seed, profile and frozen learner initialization."""
    return np.array([[[records[name, seed, arm][metric] for arm in arms]
                      for name in scenarios] for seed in seeds], dtype=float)


def distribution(cells):
    if cells.ndim != 2 or len(cells) != len(SEEDS) or not np.isfinite(cells).all():
        raise ValueError("Expected ten paired seed columns")
    rng = np.random.default_rng(445)
    sample = rng.integers(0, len(cells), size=(10000, len(cells)))
    bootstrap = cells.mean(axis=1)[sample].mean(axis=1)
    lo, hi = np.percentile(bootstrap, [2.5, 97.5])
    return tuple(map(float, (cells.mean(), np.median(cells), cells.std(ddof=1), lo, hi)))


def paired(records, family, metric, reference=None):
    cells = cube(records, FAMILIES[family], metric).mean(axis=2)
    if reference:
        cells -= cube(records, FAMILIES[reference], metric).mean(axis=2)
    return cells


def select(records):
    candidates = list(STUDENTS)
    trace = []
    for metric, tolerance in ((DELAY, .5), (WORST, 1.), (FAIR, 1.), ("spread", .5)):
        values = {}
        for k in candidates:
            if metric == "spread":
                v = np.ptp(cube(records, FAMILIES[k], DELAY).mean(axis=(0, 1)))
            else:
                v = paired(records, k, metric).mean()
            if not np.isfinite(v):
                raise ValueError("Incomplete performance evidence")
            values[k] = float(v)
        candidates = [k for k in candidates if values[k] <= min(values.values())+tolerance]
        trace.append((metric, values, candidates))
    return min(candidates, key=lambda k: (k.endswith("C"), k.startswith("3.1"))), trace
