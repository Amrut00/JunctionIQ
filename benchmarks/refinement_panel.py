"""Phase 4.4.5 fixed demand blocks and independent reference measurements."""
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
import json
import multiprocessing as mp
from pathlib import Path
from time import perf_counter
from xml.etree import ElementTree as ET

from benchmarks import phase43
from junctioniq.simulation.actuated import PROFILES, profile

ROOT = Path("outputs/imitation445")
CASES = ROOT/"cases"
SEEDS = tuple(range(20010, 20020))
PRIMARY = PROFILES[:10]
MODELS = ("B-42", "B-123", "C-42", "C-123")
REFINED = tuple("new-"+k for k in MODELS)
REF = ("native", "saturation")
ALL = REF + MODELS + REFINED
WRAPPER = ("legal", "queue", *("every-"+k for k in MODELS))
SENSORS = tuple(f"{mode}-{arm}" for mode in ("noise", "gap") for arm in ("saturation", "B-42", "C-42"))


def panel():
    for seed in SEEDS:
        for name in PROFILES if seed in SEEDS[:2] else PRIMARY:
            yield name, seed


def arms(name: str, seed: int):
    yield from ALL
    if seed in SEEDS[:2] and name in PRIMARY:
        yield from WRAPPER
    if seed == SEEDS[0] and name in ("heavy", "near_saturation"):
        yield from SENSORS


def path(name: str, seed: int, arm: str):
    return CASES/f"{name}-{seed}-{arm}.json"


def demand(name: str, seed: int):
    cfg, routes = profile(name, seed, 900)
    return cfg, ET.tostring(routes)


def publish(job, data):
    target = path(*job)
    tmp = target.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, allow_nan=False), encoding="utf8")
    tmp.replace(target)
    return target.name


def reference(job):
    name, seed, arm = job
    cfg, xml = demand(name, seed)
    rows = phase43.measure(cfg, xml, arm, None, startup=phase43.startup_lock)
    if rows[0]["demand_sha256"] != sha256(xml).hexdigest():
        raise ValueError(job)
    return publish(job, dict(row=rows[0]))


def execute(fn, selected, workers: int, initializer=phase43.initialize_pool):
    start = perf_counter()
    CASES.mkdir(exist_ok=True)
    jobs = [(n, s, k) for n, s in panel() for k in arms(n, s)
            if k in selected and not path(n, s, k).exists()]
    ctx = mp.get_context("spawn")
    with ProcessPoolExecutor(workers, mp_context=ctx, initializer=initializer,
                             initargs=(ctx.Lock(),)) as pool:
        for i, result in enumerate(pool.map(fn, jobs), 1):
            if i % 10 == 0 or i == len(jobs):
                print(i, len(jobs), round(perf_counter()-start, 2), result, flush=True)


if __name__ == "__main__":
    execute(reference, REF, 4)
