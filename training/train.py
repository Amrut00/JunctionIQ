"""Single-learner masked DQN training CLI."""
import argparse
from collections import deque
from contextlib import contextmanager
import json
from pathlib import Path
import signal
from time import perf_counter

import numpy as np
import torch

from junctioniq.environment import JunctionEnv
from .checkpoint import load, restore, save
from .config import Config
from .evaluate import evaluate, learner, summary
from .logging_local import Log


@contextmanager
def stop_signal():
    # Finish the current transition before committing learner state.
    stop = []
    previous = signal.signal(signal.SIGINT, lambda *_: stop.append(True))
    try:
        yield stop
    finally:
        signal.signal(signal.SIGINT, previous)


def train(cfg, directory, device="auto", tensorboard=False, saved=None):
    directory = Path(directory)
    if saved is None and directory.exists() and any(directory.iterdir()):
        raise ValueError("Select an empty output directory or resume a checkpoint")
    agent = learner(cfg, device)
    initial = [p.detach().clone() for p in agent.online.parameters()]
    progress = dict(episodes=0, seconds=0., elapsed=0., best=None, queue=[], partial=False,
                    scenarios={s: dict(steps=0, seconds=0., episodes=0) for s in cfg.scenarios})
    sampler = np.random.default_rng(cfg.seed+1)
    if saved:
        progress = restore(agent, saved)
        sampler.bit_generator.state = progress["sampler"]
    log = Log(directory, agent, tensorboard)
    start, first, prior = perf_counter(), agent.steps, progress["elapsed"]
    recent = deque(maxlen=20)

    def checkpoint(label):
        progress.update(sampler=sampler.bit_generator.state, elapsed=prior+perf_counter()-start)
        began = perf_counter()
        save(directory, label, agent, progress)
        log.row("checkpoints", agent.steps, kind=label, seconds=perf_counter()-began,
                partial=progress["partial"])

    def validate():
        began = perf_counter()
        rows = evaluate(agent)
        score = float(np.mean([r["mean_inclusive_s"] for r in rows]))
        for row in rows:
            log.row("evaluation", agent.steps, **row)
        log.row("scores", agent.steps, delay=score, seconds=perf_counter()-began)
        print(f"Greedy validation {agent.steps} | {score:.3f} seconds per due vehicle", flush=True)
        if progress["best"] is None or score < progress["best"]:
            progress["best"] = score
            checkpoint("best")

    def report(name):
        elapsed = perf_counter()-start
        rate = (agent.steps-first)/elapsed
        stats = {k: float(np.mean([m[k] for m in recent])) if recent else None
                 for k in ("loss", "q", "target", "grad")}
        row = dict(scenario=name, updates=agent.updates, syncs=agent.syncs, episodes=progress["episodes"],
                   epsilon=cfg.epsilon(agent.steps), replay=agent.replay.size, steps_s=rate,
                   simulated_s=progress["seconds"], elapsed_s=prior+elapsed,
                   eta_s=(cfg.budget-agent.steps)/rate if rate else 0., **stats)
        log.row("progress", agent.steps, **row)
        print(f"{agent.steps}/{cfg.budget} | " + " ".join(
            f"{k}={v:.4g}" if isinstance(v, float) else f"{k}={v}" for k, v in row.items()), flush=True)

    try:
        with stop_signal() as stop, JunctionEnv(stop_at_locked_limit=True,
                interval_gamma=cfg.gamma if cfg.exact else None) as env:
            if not saved:
                validate()
            while agent.steps < cfg.budget and not stop:
                if not progress["queue"]:
                    progress["queue"] = sampler.permutation(len(cfg.scenarios)).tolist()
                i = progress["queue"].pop()
                name = cfg.scenarios[i]
                seed = int(sampler.integers(10000, 20000))
                stats = progress["scenarios"][name]
                state, info = env.reset(seed=seed, options=dict(scenario=name, duration=cfg.duration))
                total = 0.
                progress["partial"] = True
                while agent.steps < cfg.budget and not stop:
                    mask = info["action_mask"]
                    a = int(agent.select([state], [mask], cfg.epsilon(agent.steps))[0])
                    result = env.step(a)
                    successor, reward, done, limit, info = result
                    if info["discard"]:
                        checkpoint("latest")
                        raise RuntimeError(info["reason"])
                    metrics = agent.observe(state, mask, a, result, i)
                    if metrics:
                        recent.append(metrics)
                        log.row("updates", agent.steps, update=agent.updates, **metrics)
                    state = successor
                    total += info.get("undiscounted_reward", reward)
                    stats["steps"] += 1
                    stats["seconds"] += info["elapsed_s"]
                    progress["seconds"] += info["elapsed_s"]
                    if done or limit:
                        progress["episodes"] += 1
                        stats["episodes"] += 1
                        progress["partial"] = False
                    if done or limit or agent.steps == cfg.budget or stop:
                        log.row("episodes", agent.steps, scenario=name, seed=seed, complete=done or limit,
                                **summary(env, total))
                    if agent.steps % 100 == 0 or agent.steps == cfg.budget:
                        report(name)
                    if not stop and (agent.steps % cfg.evaluate == 0 or agent.steps == cfg.budget):
                        validate()
                    if agent.steps % cfg.checkpoint == 0 and agent.steps != cfg.budget:
                        checkpoint("latest")
                    if done or limit:
                        break
            checkpoint("latest")
            changed = any(not torch.equal(a, b) for a, b in zip(initial, agent.online.parameters()))
            log.json("summary", dict(steps=agent.steps, updates=agent.updates, syncs=agent.syncs,
                     changed=changed, interrupted=bool(stop), **progress))
            return agent
    finally:
        log.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path)
    parser.add_argument("--resume", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--device", choices=("auto", "cpu", "cuda"), default="auto")
    parser.add_argument("--algorithm", choices=("dqn", "double_dqn"))
    parser.add_argument("--scenarios", nargs="+")
    parser.add_argument("--tensorboard", action="store_true")
    for key in ("budget", "seed", "evaluate", "checkpoint", "threads"):
        parser.add_argument("--"+key, type=int)
    args = parser.parse_args()
    saved = load(args.resume) if args.resume else None
    fields = json.loads(args.config.read_text()) if args.config else {}
    fields.update({k: v for k, v in vars(args).items() if k in Config.__dataclass_fields__ and v is not None})
    if saved and fields:
        parser.error("Resume uses the saved schedule and configuration")
    train(Config(**(saved["config"] if saved else fields)), args.output, args.device, args.tensorboard, saved)


if __name__ == "__main__":
    main()
