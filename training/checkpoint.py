"""Local atomic learner snapshots. SUMO is never serialized."""
from copy import deepcopy
from dataclasses import asdict
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

import torch


def atomic(path, payload):
    path = Path(path)
    path.parent.mkdir(exist_ok=True, parents=True)
    with NamedTemporaryFile(dir=path.parent, delete=False, suffix=".tmp") as tmp:
        name = Path(tmp.name)
    try:
        torch.save(payload, name)
        os.replace(name, path)
    finally:
        name.unlink(missing_ok=True)


def save(directory, label, agent, progress):
    export = dict(online=agent.online.state_dict(), config=asdict(agent.cfg))
    atomic(directory/f"{label}.pt", dict(**export, target=agent.target.state_dict(),
           optimizer=agent.optimizer.state_dict(), replay=agent.replay.pack(),
           steps=agent.steps, updates=agent.updates, syncs=agent.syncs,
           rng=agent.rng.bit_generator.state, torch_rng=torch.get_rng_state(),
           cuda_rng=torch.cuda.get_rng_state_all() if agent.device.type == "cuda" else [],
           progress=progress))
    atomic(directory/f"{label}-model.pt", export)


def load(path):
    return torch.load(path, map_location="cpu", weights_only=True)


def restore(agent, saved):
    if saved["config"].get("algorithm", "dqn") != agent.cfg.algorithm:
        raise ValueError("Checkpoint algorithm mismatch")
    agent.online.load_state_dict(saved["online"])
    agent.target.load_state_dict(saved["target"])
    # CPU Adam can retain references to moments. Repeated trials share no state.
    agent.optimizer.load_state_dict(deepcopy(saved["optimizer"]))
    agent.replay.restore(saved["replay"])
    agent.steps, agent.updates, agent.syncs = saved["steps"], saved["updates"], saved["syncs"]
    agent.rng.bit_generator.state = saved["rng"]
    torch.set_rng_state(saved["torch_rng"])
    if saved["cuda_rng"] and agent.device.type == "cuda":
        torch.cuda.set_rng_state_all(saved["cuda_rng"])
    return deepcopy(saved["progress"])
