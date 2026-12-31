"""Append paired target measurements without extra replay draws."""
from pathlib import Path

import numpy as np
import torch

from .agent import masked, targets


class PanelAudit:
    def __init__(self, agent):
        self.agent = agent
        self.advantages = []

    @torch.no_grad()
    def __call__(self, obs, state, mask, index):
        if mask[0] and any(mask[1:]):
            q = self.agent.online(torch.as_tensor(state).unsqueeze(0))[0].numpy()
            self.advantages.append(float(q[0] - max(q[1:][mask[1:]])))

    def finish(self, engine, duration):
        return dict(hold_advantage=np.mean(self.advantages) if self.advantages else None,
                    eligible=len(self.advantages))

SAMPLE = np.dtype([(k, "u1") for k in ("action", "forced", "bootstrap", "disagree")]
                  + [(k, "<f4") for k in ("elapsed", "reward", "target", "td", "gap")])


class SampleAudit:
    def __init__(self, root: Path, rows: int):
        self.path = root / "samples.bin"
        if (self.path.stat().st_size if self.path.exists() else 0) != rows * SAMPLE.itemsize:
            raise ValueError("Sample audit and checkpoint disagree")

    @torch.no_grad()
    def __call__(self, batch, predicted, y, online, target, mask, gamma):
        rows = np.zeros(len(y), SAMPLE)
        for k in ("action", "forced", "bootstrap", "elapsed", "reward"):
            rows[k] = batch[k]
        boot = batch["bootstrap"]
        if boot.any():
            a, b = (masked(q[boot], mask[boot]).argmax(1) for q in (online, target))
            rows["disagree"][boot] = (a != b).numpy()
        standard = targets(*(torch.from_numpy(batch[k]) for k in ("reward", "elapsed", "bootstrap")),
                           target, mask, gamma)
        rows["target"], rows["td"], rows["gap"] = y.numpy(), (y-predicted).numpy(), (standard-y).numpy()
        with self.path.open("ab") as stream:
            stream.write(rows.tobytes())
