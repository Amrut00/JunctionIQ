"""The deployed B-123 hierarchical policy and its checkpoint contract."""
from typing import BinaryIO

import torch
from torch import nn


class Student(nn.Module):
    width = 95

    def __init__(self):
        super().__init__()
        self.body = nn.Sequential(nn.Linear(self.width, 256), nn.ReLU(), nn.Linear(256, 256),
                                  nn.ReLU(), nn.Linear(256, 128), nn.ReLU())
        self.action = nn.Linear(128, 2)
        self.destination = nn.Linear(128, 4)

    def forward(self, x: torch.Tensor, mask: torch.Tensor):
        z = self.body(x)
        allowed = torch.stack((mask[:, 0], mask[:, 1:].any(1)), 1)
        actions = self.action(z).masked_fill(~allowed, -torch.inf)
        destinations = self.destination(z).masked_fill(~mask[:, 1:], -torch.inf)
        return actions, destinations


def load(stream: BinaryIO) -> Student:
    saved = torch.load(stream, map_location="cpu", weights_only=True)
    config = saved["config"]
    if config["schema"] != "v5-demo-1" or config["variant"] != "B":
        raise ValueError("Unexpected checkpoint schema or architecture")
    model = Student()
    model.load_state_dict(saved["state"])
    return model.eval()
