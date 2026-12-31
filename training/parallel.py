"""CPU DQN with bounded, deterministic, batched SUMO collection."""
import argparse
from collections import deque
from collections.abc import Callable
import csv
from dataclasses import asdict
import json
from pathlib import Path
from time import perf_counter
from typing import TYPE_CHECKING
import xml.etree.ElementTree as ET

import numpy as np
import psutil

from .collect import allocate, collectors, receive, WorkerFailure
from .config import Config

if TYPE_CHECKING:
    from .agent import Agent


def train(cfg: Config, root: Path, workers: int = 4, resume: bool = False,
          pilot: bool = False, cancel: Callable[[int], bool] | None = None) -> "Agent":
    from benchmarks.phase43 import measure
    from junctioniq.simulation.actuated import profile
    from .checkpoint import atomic, load, restore, save
    from .evaluate import learner
    from .logging_local import Log
    from .train import stop_signal

    root = Path(root)
    if workers not in (1, 2, 4) or cfg.budget > 50000:
        raise ValueError("Expected 1, 2 or 4 workers and at most 50,000 transitions")
    if not resume and root.exists() and any(root.iterdir()):
        raise ValueError("Expected a fresh run directory")
    agent = learner(cfg, "cpu")
    rng = np.random.default_rng(cfg.seed+1)
    state = dict(order=[], workers=workers, issued=[0]*workers, active=[None]*workers,
                 best=None, best_step=None, episodes=0, seconds=0., discarded=0, failures=0,
                 elapsed=0., validation_s=0., checkpoint_s=0., peak_mib=0., forced=0,
                 scenarios={s: dict(episodes=0, steps=0, seconds=0.) for s in cfg.scenarios})
    if resume:
        saved = load(root/"latest.pt")
        if Config(**saved["config"]) != cfg or saved["progress"]["workers"] != workers:
            raise ValueError("Keep the original configuration and worker count")
        state = restore(agent, saved)
        rng.bit_generator.state = state["rng"]
        if agent.steps == cfg.budget:
            raise ValueError("Run already complete")
        # An abrupt external kill can leave appended data beyond the last atomic save.
        # Never silently collect that portion of the budget twice.
        if (root/"actions.csv").exists():
            with (root/"actions.csv").open(newline="", encoding="utf8") as stream:
                if sum(1 for _ in csv.DictReader(stream)) != agent.steps:
                    raise ValueError("Action log and checkpoint disagree. Check the budget before recovery.")
    log = Log(root, agent, False)
    if cfg.algorithm == "double_dqn":
        from .diagnostics import PanelAudit, SampleAudit
        agent.audit = SampleAudit(root, agent.updates * cfg.batch)
    prior, start = state["elapsed"], perf_counter()
    process = psutil.Process()
    psutil.cpu_percent()
    recent = deque(maxlen=100)

    def elapsed():
        return prior+perf_counter()-start

    def snapshot(label):
        atomic(root/(label+"-model.pt"), dict(config=asdict(cfg), online=agent.online.state_dict()))

    def checkpoint():
        began = perf_counter()
        state.update(rng=rng.bit_generator.state, elapsed=elapsed())
        save(root, "latest", agent, state)
        cost = perf_counter()-began
        state["checkpoint_s"] += cost
        log.row("checkpoints", agent.steps, seconds=cost)

    def validate():
        began = perf_counter()
        results = []
        for name in cfg.validation:
            config, routes = profile(name, cfg.validation_seed, cfg.duration)
            observer = PanelAudit(agent) if agent.audit else None
            row = measure(config, ET.tostring(routes), cfg.algorithm, agent, light=True,
                          observer=observer)[0]
            log.row("validation", agent.steps, **row)
            results.append(row)
        score = sum(v["mean_inclusive_s"] for v in results)/len(results)
        if state["best"] is None or score < state["best"]:
            state.update(best=score, best_step=agent.steps)
            snapshot("best")
        cost = perf_counter()-began
        state["validation_s"] += cost
        log.row("scores", agent.steps, delay=score, seconds=cost)
        print(f"Validation {agent.steps} | delay {score:.3f} | best {state['best_step']}", flush=True)

    def report():
        rss = 0
        for p in [process, *process.children(recursive=True)]:
            try:
                rss += p.memory_info().rss
            except psutil.Error:
                pass
        state["peak_mib"] = max(state["peak_mib"], rss/2**20)
        metrics = dict(episodes=state["episodes"], updates=agent.updates, syncs=agent.syncs,
                       replay=agent.replay.size, epsilon=cfg.epsilon(agent.steps), forced=state["forced"],
                       simulated_s=state["seconds"], elapsed_s=elapsed(), cpu=psutil.cpu_percent(),
                       rss_mib=rss/2**20, rate=agent.steps/max(.001, elapsed()-state["validation_s"]))
        log.row("progress", agent.steps, **metrics)
        if agent.steps % 1000 == 0 or agent.steps == cfg.budget:
            print(f"{agent.steps}/{cfg.budget} | {metrics['rate']:.1f}/s | updates {agent.updates} "
                  f"| epsilon {metrics['epsilon']:.3f} | loss {np.mean(recent) if recent else '-'}", flush=True)

    observations = {}
    with stop_signal() as stop:
        try:
            if not resume:
                snapshot("initial")
                if not pilot:
                    validate()
                checkpoint()
            with collectors(cfg, workers) as pipes:
                while agent.steps < cfg.budget and not stop:
                    # Do not straddle an update, checkpoint, evaluation or budget boundary.
                    n = min(workers, cfg.budget-agent.steps, *(v-agent.steps%v for v in
                            (cfg.frequency, cfg.evaluate, cfg.checkpoint, 100)))
                    batch = range(n)
                    missing = [j for j in batch if j not in observations]
                    # Serialize startup through the TraCI handshake. Racing free-port
                    # probes can otherwise select the same port on Windows.
                    for j in missing:
                        if not state["active"][j]:
                            state["active"][j] = allocate(state, cfg, j, rng)
                        pipes[j].send(state["active"][j])
                        x, mask, owner, pid = receive(pipes[j])
                        observations[j] = x, mask, owner, pid
                    if len({v[3] for v in observations.values()}) != len(observations):
                        raise RuntimeError("Shared SUMO process")
                    xs, masks = zip(*(observations[j][:2] for j in batch))
                    eps = np.array([cfg.epsilon(agent.steps+j) for j in batch])
                    actions = agent.select(xs, masks, eps)
                    for j in batch:
                        pipes[j].send(int(actions[j]))
                    responses = [receive(pipes[j]) for j in batch]
                    if any(res[4]["discard"] for res, _ in responses):
                        state["discarded"] += len(responses)
                        raise WorkerFailure("Discarded simulator batch")
                    for j, (result, summary) in enumerate(responses):
                        episode = state["active"][j]
                        idx = episode["index"]
                        name = cfg.scenarios[idx]
                        action = int(actions[j])
                        stats = agent.observe(xs[j], masks[j], action, result, idx)
                        episode["actions"].append(action)
                        info = result[4]
                        state["forced"] += int(sum(masks[j]) == 1)
                        state["seconds"] += info["elapsed_s"]
                        counts = state["scenarios"][name]
                        counts["seconds"] += info["elapsed_s"]
                        counts["steps"] += 1
                        if stats:
                            recent.append(stats["loss"])
                            log.row("updates", agent.steps, update=agent.updates, **stats)
                        log.row("actions", agent.steps, worker=j, scenario=name, seed=episode["seed"],
                                forced=int(sum(masks[j])==1), requested=action, executed=info["executed"],
                                override=int(info["intervention"]), duration=info["elapsed_s"],
                                bootstrap=info["bootstrap"], truncated=result[3],
                                **({"explored": int(agent.explored[j])} if agent.audit else {}),
                                **({"raw_reward": info["undiscounted_reward"], "exact_reward": result[1]}
                                   if cfg.exact and agent.audit else {}))
                        if summary:
                            log.row("episodes", agent.steps, worker=j, scenario=name,
                                    seed=episode["seed"], **summary)
                            state["episodes"] += 1
                            counts["episodes"] += 1
                            state["active"][j] = None
                            del observations[j]
                        else:
                            observations[j] = result[0], info["action_mask"], *observations[j][2:]
                    if agent.steps % 100 == 0 or agent.steps == cfg.budget:
                        report()
                    if not pilot and (agent.steps % cfg.evaluate == 0 or agent.steps == cfg.budget):
                        validate()
                    if agent.steps % cfg.checkpoint == 0 and agent.steps < cfg.budget:
                        checkpoint()
                    if cancel and cancel(agent.steps):
                        stop.append(True)
                for j in observations:
                    pipes[j].send("summary")
                for j in observations:
                    episode = state["active"][j]
                    log.row("partial", agent.steps, worker=j, scenario=cfg.scenarios[episode["index"]],
                            seed=episode["seed"], **receive(pipes[j]))
            if agent.steps == cfg.budget:
                snapshot("final")
            checkpoint()
        except (EOFError, OSError, RuntimeError, FloatingPointError, ValueError) as exc:
            state["failures"] += 1
            log.json("failure", dict(step=agent.steps, reason=str(exc)))
            if isinstance(exc, (WorkerFailure, EOFError, TimeoutError, ConnectionError)):
                checkpoint()
            raise
        finally:
            state.update(elapsed=elapsed(), steps=agent.steps, updates=agent.updates, syncs=agent.syncs)
            log.json("summary", state)
            log.close()
    return agent


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=Path("training/phase43.json"))
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--algorithm", choices=("dqn", "double_dqn"))
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--pilot", action="store_true")
    args = parser.parse_args()
    params = json.loads(args.config.read_text())
    if args.algorithm:
        params["algorithm"] = args.algorithm
    if args.pilot:
        params.update(budget=400, warmup=128, checkpoint=400, duration=300)
    train(Config(**params), args.output, args.workers, args.resume, args.pilot)


if __name__ == "__main__":
    main()
