"""Append-only local records and optional TensorBoard scalar curves."""
import csv
from dataclasses import asdict
from importlib.metadata import version
import json
import os
import platform
import subprocess

import torch


def metadata(agent):
    git = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True)
    status = subprocess.run(["git", "status", "--porcelain"], capture_output=True, text=True)
    return dict(commit=git.stdout.strip() or None, dirty=bool(status.stdout),
                python=platform.python_version(), cpu=platform.processor(),
                gpu=torch.cuda.get_device_name() if torch.cuda.is_available() else None,
                device=str(agent.device), cuda=torch.version.cuda,
                packages={p: version(p) for p in ("torch", "numpy", "gymnasium", "traci")},
                parameters=sum(p.numel() for p in agent.online.parameters()),
                replay_bytes=agent.replay.nbytes)


class Log:
    def __init__(self, directory, agent, tensorboard):
        self.path = directory
        directory.mkdir(exist_ok=True, parents=True)
        self.writer = None
        if tensorboard:
            from torch.utils.tensorboard import SummaryWriter
            self.writer = SummaryWriter(str(directory/"tensorboard"))
        self.json("config", asdict(agent.cfg))
        self.json("system", metadata(agent))

    def json(self, name, value):
        path = self.path/f"{name}.json"
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(value, allow_nan=False, indent=2), encoding="utf8")
        os.replace(tmp, path)

    def row(self, label, step, **values):
        path = self.path/f"{label}.csv"
        row = dict(step=step, **values)
        with path.open("a", newline="", encoding="utf8") as f:
            writer = csv.DictWriter(f, fieldnames=row)
            if not f.tell():
                writer.writeheader()
            writer.writerow(row)
        if self.writer:
            group = label+"/"+values.get("scenario", "all")
            for key, value in values.items():
                if isinstance(value, (int, float)):
                    self.writer.add_scalar(group+"/"+key, value, step)

    def close(self):
        if self.writer:
            self.writer.close()
