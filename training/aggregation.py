"""One frozen-student, post-execution shadow collection round."""
import csv
from concurrent.futures import ProcessPoolExecutor
from contextlib import ExitStack
from hashlib import sha256
import json
import multiprocessing as mp
from pathlib import Path
from time import perf_counter
from xml.etree import ElementTree as ET

import numpy as np

from benchmarks import phase43
from benchmarks.imitation import checkpoint, initialize, mask_for
from junctioniq.controllers.saturation import SaturationAware
from junctioniq.environment import ACTIONS, Hold
from junctioniq.safety import Timing
from junctioniq.simulation.actuated import PROFILES, profile
from junctioniq.simulation.runner import Runner
from training.demonstrations import manifest
from training.imitation import DATA
from training.student import StudentPolicy

ROOT = Path("outputs/imitation445")
SOURCES = ("B-42", "B-123", "C-42", "C-123")
SEEDS = tuple(range(20010, 20020))
LIMIT = 20000


def prior_seeds() -> set[int]:
    used = set()
    for file in Path("outputs").rglob("*.csv"):
        if ROOT in file.parents:
            continue
        with file.open(encoding="utf-8-sig") as stream:
            rows = csv.reader(stream)
            fields = next(rows, [])
            if "seed" in fields:
                col = fields.index("seed")
                used.update(int(r[col]) for r in rows if len(r) > col and r[col].isdigit())

    def scan(value):
        if isinstance(value, list):
            for entry in value:
                scan(entry)
        elif isinstance(value, dict):
            for k, v in value.items():
                if k.endswith("seed") and str(v).isdigit():
                    used.add(int(v))
                elif isinstance(v, (list, dict)):
                    scan(v)

    for file in Path("outputs").rglob("*.json"):
        if ROOT not in file.parents:
            scan(json.loads(file.read_text(encoding="utf-8-sig")))
    if used.intersection(SEEDS):
        raise ValueError("Expanded seeds previously used")
    return used


def plan(used):
    available = sorted(set(range(10000, 20000))-used)
    seeds = np.random.default_rng(445).permutation(available)[:200]
    return [(PROFILES[i % 10], int(seed), SOURCES[(i+i//10) % 4]) for i, seed in enumerate(seeds)]


def eligible(event, mask, action, target, reviewed):
    return bool(reviewed and mask[0] and any(mask[1:]) and mask[target] and mask[action]
                and event["accepted"] and not event["fallback"] and not event["override"]
                and event["applied"] == ACTIONS[action] and event["requested"] == ACTIONS[action])


def collect(job):
    name, seed, source = job
    cfg, routes = profile(name, seed, 900)
    student_model, digest = checkpoint(source)
    student, teacher = StudentPolicy(student_model), SaturationAware()
    examples = []
    with ExitStack() as stack:
        with phase43.startup_lock:
            r = stack.enter_context(Runner(scenario=cfg, routes=routes,
                controller_factory=Hold, timing=Timing(interval=1)))
        engine = r.control.engine
        while r.time < 900:
            obs = r.step(external=True)
            student.observe(obs)
            mode = None
            if r.awaiting_action:
                mask = mask_for(engine, obs)
                action, mode = student.propose(mask)
                if action is None:
                    raise ValueError("Unavailable student sensors")
                r.resume(ACTIONS[action])
            if not r.time % 1:
                target = ACTIONS.index(teacher.decide(obs))
                if mode == "review" and r.time < 900:
                    event = engine.log[-1]
                    if event["time_s"] != obs.time_s:
                        raise ValueError("Callback mismatch")
                    if eligible(event, mask, action, target, teacher.decision is not None):
                        examples.append((student.vector, mask, action, target, obs.time_s))
        summary = r.metrics.summary()
        if (engine.fault or engine.counts["fallbacks"] or r.control.uncleared
                or any(h.avoidable for h in engine.service.history.values())
                or any(summary[k] for k in ("collisions", "teleports", "unaccounted"))):
            raise RuntimeError("Unsafe collection")
    return dict(scenario=name, seed=seed, source=source, model=digest,
                demand=sha256(ET.tostring(routes)).hexdigest()), examples


def generate(workers=6):
    start = perf_counter()
    prior = prior_seeds()
    original = manifest(DATA)
    if any(e["seed"] not in prior for e in original["episodes"]):
        raise ValueError("Incomplete exclusion set")
    jobs = plan(prior)
    ROOT.mkdir(exist_ok=False)
    info = dict(schema="aggregation-1", teacher="saturation", generation=445, excluded=sorted(prior),
                original=sha256((DATA/"manifest.json").read_bytes()).hexdigest(), episodes=[])
    (ROOT/"plan.json").write_text(json.dumps(dict(**info, jobs=jobs)))
    ctx = mp.get_context("spawn")
    rows = []
    with ProcessPoolExecutor(workers, mp_context=ctx, initializer=initialize,
                             initargs=(ctx.Lock(),)) as pool:
        for start_idx in range(0, len(jobs), workers):
            for meta, examples in pool.map(collect, jobs[start_idx:start_idx+workers]):
                kept = examples[:LIMIT-len(rows)]
                i = len(info["episodes"])
                rows.extend((*r, i) for r in kept)
                info["episodes"].append(dict(**meta, id=i, count=len(kept)))
            print(len(info["episodes"]), len(rows), round(perf_counter()-start, 1), flush=True)
            if len(rows) == LIMIT:
                break
    file = ROOT/"round.npz"
    arrays = dict(zip(("x", "mask", "student", "y", "time", "episode"), map(np.asarray, zip(*rows))))
    np.savez_compressed(file, **arrays)
    info.update(seconds=perf_counter()-start, sha256=sha256(file.read_bytes()).hexdigest())
    (ROOT/"round.json").write_text(json.dumps(info, indent=2))


if __name__ == "__main__":
    generate()
