"""Independent closed-loop evaluation and frozen development replay checks."""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from contextlib import ExitStack
from functools import lru_cache
from hashlib import sha256
import json
import multiprocessing as mp
from time import perf_counter
from xml.etree import ElementTree as ET

import numpy as np
import torch

from benchmarks import phase43, phase441, phase442
from benchmarks.actuated import Trace
from benchmarks.phase441_report import load_cases, validate_case
from junctioniq.common.observations import DIRECTIONS
from junctioniq.environment import ACTIONS, Hold
from junctioniq.safety import Timing
from junctioniq.simulation.actuated import profile
from junctioniq.simulation.runner import Runner
from training.demonstrations import manifest, read_episode
from training.imitation import DATA, ROOT, RUNS, load
from training.student import StudentPolicy

CASES = ROOT/"cases"


def initialize(lock):
    torch.set_num_threads(1)
    phase43.initialize_pool(lock)


@lru_cache(maxsize=6)
def checkpoint(run: str):
    path = ROOT/run/"best.pt"
    config = torch.load(path, map_location="cpu", weights_only=True)["config"]
    if (f'{config["variant"]}-{config["seed"]}' != run
            or config["manifest"] != sha256((DATA/"manifest.json").read_bytes()).hexdigest()):
        raise ValueError("Wrong student or dataset")
    return load(path), sha256(path.read_bytes()).hexdigest()


def development():
    episodes = [e for e in manifest(DATA)["episodes"] if e["group"] == "development"][:10]
    if [e["scenario"] for e in episodes] != list(phase43.PROFILES[:10]):
        raise ValueError("Expected one episode per profile")
    return episodes


def path_for(name, seed, run):
    return CASES/f"{name}-{seed}-{run}.json"


def mask_for(engine, obs):
    legal = engine.legal_green(obs)
    return np.array([a in legal for a in ACTIONS], dtype=bool)


def trial(job):
    cfg, xml, run, replay = job
    model, digest = checkpoint(run)
    student = StudentPolicy(model)
    name, seed = cfg["name"], cfg["seed"]
    demand = sha256(xml).hexdigest()
    recorded = read_episode(DATA, replay) if replay else None
    shadow = None
    if seed == 20000 and name in phase43.PROFILES[:10]:
        from junctioniq.controllers.saturation import SaturationAware
        shadow = SaturationAware()
    modes, reviews, vectors, masks = Counter(), [], [], []
    with ExitStack() as stack:
        with phase43.startup_lock:
            runner = stack.enter_context(Runner(scenario=cfg, routes=ET.fromstring(xml),
                controller_factory=Hold, timing=Timing(interval=1), analytics=True))
        trace = Trace(runner)
        engine = runner.control.engine
        while runner.time < 900:
            obs = runner.step(external=True)
            student.observe(obs)
            now = runner.time
            if recorded is not None and not now % 1:
                i = int(now)-1
                expected = np.concatenate((recorded["base"][i], recorded["extra"][i]))
                if not np.array_equal(expected, student.vector) or student.review != recorded["review"][i]:
                    raise ValueError(("Causal feature mismatch", name, now))
            mode = None
            if runner.awaiting_action:
                mask = mask_for(engine, obs)
                if recorded is not None:
                    if not np.array_equal(mask, recorded["mask"][i]):
                        raise ValueError(("Mask mismatch", name, now))
                    runner.resume(ACTIONS[recorded["request"][i]])
                elif now == 900:
                    runner.resume()
                else:
                    choice, mode = student.propose(mask)
                    modes[mode] += 1
                    runner.resume(ACTIONS[choice] if choice is not None else None)
                    if mode == "review":
                        vectors.append(student.vector)
                        masks.append(mask)
                        reviews.append(dict(time=now, side=obs.signal.green, action=choice,
                                            elapsed=obs.signal.green_s))
            # Independent observer receives the captured frame only after execution.
            if shadow is not None and not now % 1:
                target = ACTIONS.index(shadow.decide(obs))
                if mode == "review":
                    reviews[-1].update(shadow=target, legal=bool(mask[target]))
            trace.sample(runner)
        rows = [dict(scenario=name, seed=seed, controller=run, demand_sha256=demand,
                     side=side, **trace.row(runner, side)) for side in ("total", *DIRECTIONS)]
        t = rows[0]
        t.update(phase43.behavior(engine, 900, 1))
        t.update(worst_direction_s=max(r["mean_inclusive_s"] for r in rows[1:]
                                       if r["mean_inclusive_s"] is not None),
                 safety_overrides=engine.counts["safety"], transition_s=t["yellow_s"]+t["clearance_s"],
                 policy_us=float(np.mean(student.latencies)) if student.latencies else None)
        validate_case(rows, name, seed, run, demand)
        if engine.fault or engine.counts["fallbacks"] or runner.control.uncleared:
            raise RuntimeError(engine.counts)
        if replay:
            if demand != replay["demand_sha256"] or any(
                    t[k] != replay[k] for k in ("crossed", "mean_inclusive_s", "peak_queue")):
                raise ValueError("Development replay diverged")
            return name
        if sum(modes.values()) != t["opportunities"]:
            raise ValueError("Missing boundary")
        path = path_for(name, seed, run)
        if reviews:
            np.savez_compressed(path.with_suffix(".npz"), x=np.stack(vectors), mask=np.stack(masks))
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(dict(rows=rows, model=digest, modes=modes, reviews=reviews,
                                       latency=student.latencies), allow_nan=False))
        tmp.replace(path)
        return path.name


def archive():
    results, _ = load_cases(models={**phase441.MODELS, **phase442.MODELS},
                            arms=phase442.ARMS, locate=phase442.locate)
    phase442.validate_archive(results)
    return [r for r in results if r["side"] == "total"]


def dev_inputs():
    for ep in development():
        cfg, routes = profile(ep["scenario"], ep["seed"], 900)
        xml = ET.tostring(routes)
        if sha256(xml).hexdigest() != ep["demand_sha256"]:
            raise ValueError("Development demand mismatch")
        yield cfg, xml, ep


def evaluate(workers: int, resume: bool):
    start = perf_counter()
    CASES.mkdir(exist_ok=True)
    ctx = mp.get_context("spawn")
    with ProcessPoolExecutor(workers, mp_context=ctx, initializer=initialize,
                             initargs=(ctx.Lock(),)) as pool:
        replay = [(cfg, xml, RUNS[0], ep) for cfg, xml, ep in dev_inputs()]
        print("Verified causal replays", list(pool.map(trial, replay)), flush=True)
        print("Verified historical cases", len(archive()), flush=True)
        for panel, inputs in (("development", [(c, x) for c, x, _ in dev_inputs()]),
                              ("validation", list(phase441.inputs()))):
            jobs = [(c, x, run, None) for c, x in inputs for run in RUNS
                    if not resume or not path_for(c["name"], c["seed"], run).exists()]
            for i, result in enumerate(pool.map(trial, jobs), 1):
                if i % 12 == 0 or i == len(jobs):
                    print(panel, i, len(jobs), round(perf_counter()-start, 1), result, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    evaluate(args.workers, args.resume)
