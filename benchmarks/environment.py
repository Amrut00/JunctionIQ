"""Matched external-control validation and sequential Gymnasium timing."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
from pathlib import Path
from time import perf_counter
import xml.etree.ElementTree as ET

import numpy as np

from benchmarks.actuated import save
from junctioniq.controllers import Action
from junctioniq.common.catalog import display
from junctioniq.controllers.registry import REGISTRY
from junctioniq.environment import ACTIONS, Hold, JunctionEnv, NAMES
from junctioniq.simulation.actuated import profile
from junctioniq.simulation.runner import Runner

CASES = ("balanced", "heavy", "near_saturation", "directional_imbalance", "uturn_heavy")
ARMS = ("hold", "first", "random", "cyclic", "actuated", "adaptive", "saturation")
OUT = Path("outputs/environment")


def check(r):
    e = r.control.engine
    m = r.metrics.summary()
    assert not any((e.fault, r.control.uncleared, e.counts["fallbacks"], m["unaccounted"],
                    m["teleports"], m["collisions"], sum(h.avoidable for h in e.service.history.values())))
    assert e.counts["ticks"] == 1800
    for t in e.transitions:
        assert t["duration_s"] >= {"green": 10, "yellow": 3, "all_red": 6, "waiting": 0}[t["previous"]]
    return m, list(e.transitions)


def drive(env, name, seed, arm):
    start = perf_counter()
    _, info = env.reset(seed=seed, options=dict(scenario=name))
    reset = perf_counter()-start
    rng = np.random.default_rng(seed)
    runner = env.runner
    e = runner.control.engine
    script = {}
    total = 0.
    steps = 0
    while True:
        mask = info["action_mask"]
        assert mask.any()
        action = 0
        if runner.awaiting_action:
            if arm in REGISTRY:
                action = ACTIONS.index(e.controller.decide(runner.observation))
            elif arm == "first":
                action = int(mask.argmax())
            elif arm == "random":
                action = int(rng.choice(np.flatnonzero(mask)))
            script[runner.time] = ACTIONS[action]
        _, reward, done, limit, info = env.step(action)
        assert not info["discard"] and reward <= 0
        if arm in ("random", "first"):
            assert info["valid"]
        total += reward
        steps += 1
        if done or limit:
            break
    wall = perf_counter()-start
    result, transitions = check(runner)
    assert abs(total*100+result["inclusive_delay_s"]) < 1e-6
    row = dict(scenario=name, seed=seed, arm=arm,
               sha256=sha256(ET.tostring(runner.routes)).hexdigest(),
               transitions=steps, reward=round(total, 6), zone_s=env.ledger.zone,
               fairness=e.counts["fairness"], safety=e.counts["safety"],
               **{k: result[k] for k in ("crossed", "mean_inclusive_s", "inclusive_delay_s",
                   "stopped_vehicle_s", "inserted_delay_s", "pending_delay_s", "unfinished",
                   "pending", "max_wait_s", "p95_wait_s")})
    timing = dict(reset_s=reset, wall_s=wall, ticks_s=1800/wall, decisions_s=steps/wall,
                  simulation_rate=900/wall, encode_us=env.encoding_ns/env.encoder.samples/1000,
                  reward_us=env.reward_ns/1800/1000, safety_us=e.processing_ns/1800/1000,
                  preview_us=env.preview_ns/env.encoder.samples/1000)
    return row, timing, script, (result, transitions)


def validate(case):
    name, seed, arm = case
    entry = REGISTRY.get(arm)
    interval = entry.timing.interval if entry else 1
    with JunctionEnv(interval=interval, controller_factory=entry.factory if entry else Hold) as env:
        row, _, script, outcome = drive(env, name, seed, arm)

        class Replay:
            name = "Proposal replay"

            def decide(self, obs):
                return script.get(obs.time_s, Action.HOLD)

        cfg, routes = profile(name, seed, 900)
        assert sha256(ET.tostring(routes)).hexdigest() == row["sha256"]
        with Runner(scenario=cfg, routes=routes, timing=env.timing,
                    controller_factory=entry.factory if entry else Replay) as direct:
            direct.step(1800)
            assert outcome == check(direct), case
        return row, env.encoder.clipped, env.encoder.samples


def validation(workers):
    OUT.mkdir(exist_ok=True, parents=True)
    cases = [(n, seed, arm) for n in CASES for seed in (42, 123) for arm in ARMS]
    rows = []
    counts = np.zeros(len(NAMES), dtype=int)
    samples = 0
    with ProcessPoolExecutor(max_workers=workers) as pool:
        for row, clipped, length in pool.map(validate, cases):
            rows.append(row)
            counts += clipped
            samples += length
            print(len(rows), row["scenario"], row["seed"], display(row["arm"]), flush=True)
    for n in CASES:
        for seed in (42, 123):
            group = [r for r in rows if r["scenario"] == n and r["seed"] == seed]
            assert len({r["sha256"] for r in group}) == 1
            assert sorted(group, key=lambda r: -r["reward"]) == sorted(group, key=lambda r: r["mean_inclusive_s"])
    save(OUT/"validation.csv", rows)
    save(OUT/"clipping.csv", [dict(feature=k, clipped=int(v), samples=samples, pct=100*v/samples)
                              for k, v in zip(NAMES, counts)])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, default=4)
    validation(parser.parse_args().workers)
