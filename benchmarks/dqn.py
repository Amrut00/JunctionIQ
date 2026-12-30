"""Short Windows spawn benchmarks. No worker owns a learner."""
import argparse
import csv
import multiprocessing as mp
import os
from pathlib import Path
import statistics
import subprocess
import threading
from time import perf_counter

import numpy as np
import psutil


def worker(pipe):
    from junctioniq.environment import JunctionEnv
    try:
        with JunctionEnv(stop_at_locked_limit=True) as env:
            while True:
                cmd = pipe.recv()
                if cmd is None:
                    break
                if isinstance(cmd, tuple):
                    scenario, seed, duration = cmd
                    state, info = env.reset(seed=seed, options=dict(scenario=scenario, duration=duration))
                    pipe.send((state, info, os.getpid(), env.runner.proc.pid))
                else:
                    pipe.send(env.step(cmd))
    finally:
        pipe.close()


def receive(pipe):
    if not pipe.poll(60):
        raise TimeoutError("SUMO worker timeout")
    return pipe.recv()


def collect(agent, count, duration=300):
    ctx = mp.get_context("spawn")
    pool = []
    before = agent.steps
    pids = set()
    try:
        for _ in range(count):
            parent, child = ctx.Pipe()
            process = ctx.Process(target=worker, args=(child,))
            process.start()
            child.close()
            pool.append((parent, process))
        cases = ["balanced", "heavy", "near_saturation", "directional_imbalance"]
        for offset in range(0, len(cases), count):
            for j, (pipe, _) in enumerate(pool):
                pipe.send((cases[offset+j], 42, duration))
            active = {}
            for j, (pipe, _) in enumerate(pool):
                state, info, owner, pid = receive(pipe)
                pids.add((owner, pid))
                active[j] = state, info["action_mask"]
            while active:
                indices = list(active)
                states, masks = zip(*active.values())
                actions = agent.select(states, masks, .25)
                for j, a in zip(indices, actions):
                    pool[j][0].send(int(a))
                for j, a in zip(indices, actions):
                    result = receive(pool[j][0])
                    state, _, done, limit, info = result
                    if info["discard"] or not info["valid"]:
                        raise RuntimeError(info)
                    agent.observe(*active[j], int(a), result, agent.cfg.scenarios.index(cases[offset+j]))
                    if done or limit:
                        del active[j]
                    else:
                        active[j] = state, info["action_mask"]
    finally:
        for pipe, p in pool:
            if p.is_alive():
                try:
                    pipe.send(None)
                except OSError:
                    pass
            pipe.close()
        for _, p in pool:
            p.join(15)
            if p.is_alive():
                p.terminate()
                p.join(5)
    assert len({x for x, _ in pids}) == count and all(p.exitcode == 0 for _, p in pool)
    return agent.steps-before, pids


def micro(agent, batch):
    import torch
    dev = agent.device

    def latency(call):
        for _ in range(10):
            call()
        if dev.type == "cuda":
            torch.cuda.synchronize()
        start = perf_counter()
        for _ in range(80):
            call()
        if dev.type == "cuda":
            torch.cuda.synchronize()
        return 1e6*(perf_counter()-start)/80

    x = torch.as_tensor(batch["state"], device=dev)
    with torch.no_grad():
        single = latency(lambda: agent.online(x[:1]))
        batched = latency(lambda: agent.online(x))
    return single, batched, latency(lambda: agent.update(batch))


def monitor(stop, memory, gpu):
    root = psutil.Process()
    while not stop.is_set():
        rss = 0
        for proc in [root, *root.children(recursive=True)]:
            try:
                rss += proc.memory_info().rss
            except psutil.Error:
                pass
        memory.append(rss / 2**20)
        try:
            value = subprocess.check_output(["nvidia-smi", "--query-gpu=utilization.gpu",
                    "--format=csv,noheader,nounits"], timeout=3, creationflags=getattr(
                        subprocess, "CREATE_NO_WINDOW", 0))
            gpu.append(int(value.splitlines()[0]))
        except (OSError, ValueError, subprocess.SubprocessError):
            pass
        stop.wait(.3)


def main():
    import torch
    from training.config import Config
    from training.evaluate import learner
    from training.checkpoint import load, restore

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkpoint")
    args = parser.parse_args()
    saved = load(args.checkpoint)
    out = Path("outputs/dqn_hardware")
    out.mkdir(parents=True, exist_ok=True)
    if len(saved["replay"][1]["action"]) < saved["config"]["warmup"]:
        raise ValueError("Expected a warmed replay")
    devices = ["cpu"] + (["cuda"] if torch.cuda.is_available() else [])
    with (out/"timing.csv").open("w", newline="") as file:
        writer = csv.writer(file)
        writer.writerow("device threads single_us batch_us update_us".split())
        for device in devices:
            for threads in ((1, 2, 4) if device == "cpu" else (1,)):
                cfg = Config(**(saved["config"] | dict(threads=threads)))
                agent = learner(cfg, device)
                restore(agent, saved)
                values = micro(agent, agent.replay.sample(cfg.batch, agent.rng))
                writer.writerow([device, threads, *values])
                print(device, threads, values, flush=True)
    with (out/"parallel.csv").open("w", newline="") as file:
        writer = csv.writer(file)
        writer.writerow("device workers steps updates wall_s steps_s cpu_pct gpu_pct rss_mib vram_mib".split())
        for device in devices:
            for workers in (1, 2, 4):
                agent = learner(Config(**saved["config"]), device)
                restore(agent, saved)
                if device == "cuda":
                    torch.cuda.synchronize()
                    torch.cuda.reset_peak_memory_stats()
                stop, memory, gpu = threading.Event(), [], []
                sampler = threading.Thread(target=monitor, args=(stop, memory, gpu), daemon=True)
                sampler.start()
                psutil.cpu_percent()
                start = perf_counter()
                try:
                    n, _ = collect(agent, workers)
                    if device == "cuda":
                        torch.cuda.synchronize()
                    elapsed = perf_counter()-start
                    cpu = psutil.cpu_percent()
                finally:
                    stop.set()
                    sampler.join()
                row = [device, workers, n, agent.updates-saved["updates"], elapsed, n/elapsed,
                       cpu, statistics.mean(gpu) if gpu else None, max(memory),
                       torch.cuda.max_memory_allocated()/2**20 if device == "cuda" else 0]
                print(row, flush=True)
                writer.writerow(row)
                file.flush()


if __name__ == "__main__":
    main()
