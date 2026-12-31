"""Independent offline student runs and prespecified one-action branches."""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from contextlib import ExitStack, nullcontext
from dataclasses import replace
from functools import lru_cache
from hashlib import sha256
import json
import multiprocessing as mp
from statistics import fmean
from xml.etree import ElementTree as ET

import numpy as np
import torch

from benchmarks import phase43
from benchmarks.actuated import Trace
from benchmarks.imitation import checkpoint, initialize, mask_for
from benchmarks.phase441_report import validate_case
from benchmarks.refinement_panel import (MODELS, REFINED, ROOT, SEEDS, SENSORS, WRAPPER,
                                         demand, execute, path, publish)
from junctioniq.common.observations import DIRECTIONS
from junctioniq.controllers.saturation import SaturationAware
from junctioniq.environment import ACTIONS, Hold
from junctioniq.safety import Timing
from junctioniq.simulation.runner import Runner
from training.imitation import load
from training.student import StudentPolicy

TARGETS = ("heavy", "near_saturation", "uturn_heavy", "directional_imbalance")


@lru_cache(maxsize=8)
def model(key):
    if key in MODELS:
        return checkpoint(key)
    run = key.removeprefix("new-")
    file = ROOT/run/"best.pt"
    cfg = torch.load(file, weights_only=True, map_location="cpu")["config"]
    info = json.loads((ROOT/"round.json").read_text())
    if (run != f'{cfg["variant"]}-{cfg["seed"]}' or cfg["provenance"] != info["sha256"]
            or cfg["manifest"] != info["original"]):
        raise ValueError("Stale refinement checkpoint")
    return load(file), sha256(file.read_bytes()).hexdigest()


def perturb(obs, mode: str):
    # A deterministic common error tape indexed by side and sample, no episode metadata.
    if mode == "gap" and any(start <= obs.time_s < start+3 for start in (180, 450, 720)):
        return replace(obs, valid=False)
    if mode != "noise":
        return obs
    sides = {}
    for i, side in enumerate(DIRECTIONS):
        a = obs.approaches[side]
        error = ((int(obs.time_s*2)*37 + i*73) % 101-50)/50
        sides[side] = replace(a, speed_mps=max(0., a.speed_mps + error) if a.vehicles else 0.)
    return replace(obs, approaches=sides)


def proposal(policy, mask, obs, mode):
    if not obs.valid or policy.vector is None:
        return 0, "gap"
    if mode == "every":
        policy.review = True
    if mode in ("legal", "queue"):
        if mask.sum() == 1:
            return int(mask.argmax()), "single"
        if mask[0] and not policy.review:
            return 0, "scheduled"
        legal = np.flatnonzero(mask)
        if mode == "legal":
            return int(legal[0]), "review" if mask[0] else "mandatory"
        best = max((int(i) for i in legal if i), key=lambda i: obs.approaches[DIRECTIONS[i-1]].queue)
        return best, "review" if mask[0] else "mandatory"
    return policy.propose(mask)


def disagreement(action, target, repeat):
    if action == target:
        return "agreement"
    if not action:
        return "repeat" if repeat else "miss"
    return "extra" if not target else "destination"


def snapshot(r):
    total = r.metrics.summary()
    return dict(cost=total["inclusive_delay_s"], crossed=total["crossed"],
                queue=sum(r.metrics.queue_seconds[s] for s in DIRECTIONS),
                fair=r.control.engine.counts["fairness"], due=total["due"],
                sides=[r.metrics.summary(s) for s in DIRECTIONS])


def window(before, after):
    waits = [(b["stopped_vehicle_s"]-a["stopped_vehicle_s"])/max(1, b["due"])
             for a, b in zip(before["sides"], after["sides"])]
    return dict(delay=(after["cost"]-before["cost"])/max(1, after["due"]),
                throughput=(after["crossed"]-before["crossed"])*30,
                queue=(after["queue"]-before["queue"])/120, worst_wait=max(waits),
                fairness=after["fair"]-before["fair"])


def run(job, branch=None, correct=False):
    name, seed, arm = job
    mode = arm.split("-")[0] if arm in WRAPPER+SENSORS else "normal"
    key = arm.split("-", 1)[1] if mode in ("noise", "gap", "every") else arm
    net, digest = model(key) if key in MODELS+REFINED else (None, None)
    student = StudentPolicy(net)
    teacher = SaturationAware() if key in MODELS+REFINED+("saturation",) else None
    cfg, xml = demand(name, seed)
    route_hash = sha256(xml).hexdigest()
    counts, candidates = Counter(), {}
    previous_miss = None
    horizon = branch["time"]+120 if branch else 900
    with ExitStack() as stack:
        with phase43.startup_lock:
            r = stack.enter_context(Runner(scenario=cfg, routes=ET.fromstring(xml),
                controller_factory=Hold, timing=Timing(interval=1), analytics=True))
        trace = Trace(r)
        engine = r.control.engine
        for _ in range(int(horizon*2)):
            actual = r.step(external=True)
            obs = perturb(actual, mode)
            now = r.time
            student.observe(obs)
            reviewed = student.review
            action, kind = None, None
            if key == "saturation" and now % 1 == 0:
                action = ACTIONS.index(teacher.decide(obs)) if obs.valid else 0
            if r.awaiting_action:
                mask = mask_for(engine, actual)
                if key != "saturation":
                    action, kind = proposal(student, mask, obs, mode)
                    if action is None or (kind != "gap" and not mask[action]):
                        raise ValueError("Invalid student selection")
                    if now < 900:
                        counts[kind] += 1
                if branch and now == branch["time"]:
                    prefix = state_hash(student, mask, engine)
                    if (action != branch["action"] or not mask[branch["target"]]
                            or route_hash != branch["demand"] or (correct and prefix != branch["prefix"])):
                        raise ValueError("Counterfactual prefix mismatch")
                    before = snapshot(r)
                    if correct:
                        action = branch["target"]
                if now == 900 and key != "saturation":
                    r.resume()
                else:
                    r.resume(ACTIONS[action])
                # Candidate hashes were taken after resume, including an immediate yellow.
                if branch and now == branch["time"] and not correct:
                    if branch["hash"] != state_hash(student, mask, engine):
                        raise ValueError("Original trajectory did not reproduce")
                    branch["prefix"] = prefix
            if teacher is not None and key != "saturation" and not now % 1 and obs.valid:
                target = ACTIONS.index(teacher.decide(obs))
                if kind == "review" and now < 900:
                    if not reviewed:
                        counts["off_clock"] += 1
                        counts["off_switch"] += int(action != 0)
                    elif mask[target] and teacher.decision is not None:
                        green = (obs.signal.green, now-obs.signal.green_s)
                        category = disagreement(action, target, previous_miss == green)
                        previous_miss = green if category in ("miss", "repeat") else None
                        counts[category] += 1
                        if (not branch and arm == "C-42" and name in TARGETS and now <= 780
                                and category != "agreement" and category not in candidates):
                            candidates[category] = dict(name=name, seed=seed, time=now, action=action,
                                target=target, demand=route_hash, side=green[0], elapsed=obs.signal.green_s,
                                queues=[obs.approaches[s].queue for s in DIRECTIONS],
                                congested=bool(student.vector[-2]), hash=state_hash(student, mask, engine))
                    else:
                        counts["masked"] += 1
            trace.sample(r)
        stats = r.metrics.summary()
        if (engine.fault or r.control.uncleared or trace.uncleared or engine.counts["fallbacks"]
                or any(stats[k] for k in ("collisions", "teleports", "unaccounted"))
                or any(h.avoidable for h in engine.service.history.values())):
            raise RuntimeError(job)
        if branch:
            return window(before, snapshot(r))
        rows = [dict(controller=arm, scenario=name, seed=seed, demand_sha256=route_hash, side=s,
                     **trace.row(r, s)) for s in ("total", *DIRECTIONS)]
        t = rows[0]
        t.update(phase43.behavior(engine, 900, 1))
        t.update(worst_direction_s=max(v["mean_inclusive_s"] for v in rows[1:]
                                       if v["mean_inclusive_s"] is not None),
                 safety_overrides=engine.counts["safety"], transition_s=t["yellow_s"]+t["clearance_s"],
                 policy_us=fmean(student.latencies) if student.latencies else None)
        validate_case(rows, name, seed, arm, route_hash)
        return publish(job, dict(row=t, counts=dict(counts), model=digest, candidates=candidates))


def state_hash(student, mask, engine):
    prefix = json.dumps(list(engine.transitions), sort_keys=True).encode()
    return sha256(student.vector.tobytes()+mask.tobytes()+prefix).hexdigest()


def compare_branch(sample):
    job = sample["name"], sample["seed"], "C-42"
    original = run(job, sample)
    changed = run(job, sample, True)
    return dict(**sample, original=original, changed=changed)


def counterfactual(workers):
    selected = {}
    for name in TARGETS:
        for seed in SEEDS:
            case = json.loads(path(name, seed, "C-42").read_text())
            for category, sample in case["candidates"].items():
                selected.setdefault((name, category), dict(**sample, category=category))
    if workers == 1:
        initialize(nullcontext())
        pairs = [compare_branch(sample) for sample in selected.values()]
    else:
        ctx = mp.get_context("spawn")
        with ProcessPoolExecutor(workers, mp_context=ctx, initializer=initialize,
                                 initargs=(ctx.Lock(),)) as pool:
            pairs = list(pool.map(compare_branch, selected.values()))
    (ROOT/"branches.json").write_text(json.dumps(pairs, allow_nan=False))
    print(len(pairs), "verified pairs")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("panel", choices=("original", "refined", "branches"))
    parser.add_argument("--workers", type=int, default=6)
    args = parser.parse_args()
    if args.panel == "branches":
        counterfactual(args.workers)
    else:
        selected = REFINED if args.panel == "refined" else MODELS+WRAPPER+SENSORS
        execute(run, selected, args.workers, initialize)
