"""Bounded lockstep collection. Each child owns exactly one environment."""
from contextlib import contextmanager
from collections.abc import Iterator
import multiprocessing as mp
from multiprocessing.connection import Connection
import os
import signal
from traceback import format_exc

import numpy as np
from traci.exceptions import TraCIException

from junctioniq.environment import JunctionEnv
from .config import Config


def allocate(progress: dict, cfg: Config, worker: int, rng: np.random.Generator) -> dict:
    """Disjoint per-worker permutations, global balanced scenario blocks."""
    if not progress["order"]:
        progress["order"] = rng.permutation(len(cfg.scenarios)).tolist()
    count = progress["workers"]
    cursor = progress["issued"][worker]
    seeds = np.arange(10000+worker, 20000, count)
    if cursor >= len(seeds):
        raise RuntimeError("Training seed stream exhausted")
    perm = np.random.default_rng([cfg.seed, worker, count]).permutation(seeds)
    progress["issued"][worker] += 1
    return dict(index=progress["order"].pop(), seed=int(perm[cursor]), actions=[])


def report(env: JunctionEnv, total: float) -> dict:
    from benchmarks.phase43 import behavior
    r = env.runner
    e = r.control.engine
    m = r.metrics.summary()
    if abs(total*100 + m["inclusive_delay_s"]) > 1e-5:
        raise RuntimeError("Delay mismatch")
    if (e.fault or r.control.uncleared or e.counts["fallbacks"] or m["unaccounted"]
            or m["collisions"] or m["teleports"] or any(h.avoidable for h in e.service.history.values())):
        raise RuntimeError("Invariant violation")
    greens = [v["duration_s"] for v in e.transitions if v["previous"] == "green"]
    return dict(reward=total, **m, **behavior(e, r.time, 1), fairness=e.counts["fairness"],
                safety=e.counts["safety"], deadlines=sum(h.avoidable+h.unavoidable
                for h in e.service.history.values()), avg_green_s=sum(greens)/max(1, len(greens)),
                completed_greens=len(greens), transition_s=e.now-sum(h.green_s for h in e.service.history.values()))


def worker(pipe: Connection, cfg: Config) -> None:
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    try:
        with JunctionEnv(stop_at_locked_limit=True, interval_gamma=cfg.gamma if cfg.exact else None) as env:
            while True:
                request = pipe.recv()
                if request is None:
                    return
                if request == "summary":
                    pipe.send(report(env, total))
                elif isinstance(request, dict):
                    name = cfg.scenarios[request["index"]]
                    for attempt in range(2):
                        try:
                            state, info = env.reset(seed=request["seed"], options=dict(
                                scenario=name, duration=cfg.duration))
                            break
                        except TraCIException as exc:
                            if attempt or "server already finished" not in str(exc):
                                raise
                            print(f"Retrying SUMO startup for {name} {request['seed']}", flush=True)
                    total = 0.
                    # Reconstruct an interrupted episode without inserting duplicate experience.
                    for action in request["actions"]:
                        state, reward, end, limit, info = env.step(action)
                        if end or limit or not info["valid"]:
                            raise RuntimeError("Invalid restore trace")
                        total += info.get("undiscounted_reward", reward)
                    pipe.send((state, info["action_mask"], os.getpid(), env.runner.proc.pid))
                else:
                    result = env.step(request)
                    _, reward, end, limit, info = result
                    if info["discard"]:
                        pipe.send((result, None))
                        return
                    total += info.get("undiscounted_reward", reward)
                    pipe.send((result, report(env, total) if end or limit else None))
    except EOFError:
        pass
    except Exception:
        pipe.send(format_exc())
    finally:
        pipe.close()


class WorkerFailure(RuntimeError):
    pass


def receive(pipe: Connection):
    if not pipe.poll(120):
        raise TimeoutError("No worker response")
    result = pipe.recv()
    if isinstance(result, str):
        raise WorkerFailure(result)
    return result


@contextmanager
def collectors(cfg: Config, count: int) -> Iterator[list[Connection]]:
    ctx = mp.get_context("spawn")
    group = []
    try:
        for _ in range(count):
            parent, child = ctx.Pipe()
            process = ctx.Process(target=worker, args=(child, cfg))
            process.start()
            child.close()
            group.append((parent, process))
        yield [pipe for pipe, _ in group]
    finally:
        for pipe, process in group:
            try:
                pipe.send(None)
            except OSError:
                pass
        for pipe, process in group:
            process.join(15)
            pipe.close()
            if process.is_alive():
                process.terminate()
                process.join(5)
