"""Track half-second detector history and decide at eligible whole seconds."""
from time import perf_counter_ns

import numpy as np
import torch

from junctioniq.common.observations import Observation
from .features import Encoder
from .model import Student


class Independent:
    def __init__(self, model: Student):
        self.model = model
        self.encoder = Encoder()
        self.vector = None
        self.latencies = []
        self.last_outputs = None

    def observe(self, obs: Observation) -> None:
        self.encoder.track(obs)
        self.vector = None
        if not obs.time_s % 1 and obs.signal.green and obs.signal.green_s >= 10:
            x = self.encoder.encode(obs)
            if x[20:84:21].all():
                self.vector = x

    @torch.inference_mode()
    def propose(self, mask: np.ndarray) -> tuple[int | None, str]:
        self.last_outputs = None
        if self.vector is None or not mask.any():
            return None, "fallback"
        if mask.sum() == 1:
            return int(mask.argmax()), "single"
        start = perf_counter_ns()
        outputs = self.model(torch.from_numpy(self.vector[None, :self.model.width]),
                             torch.from_numpy(mask[None, :]))
        self.last_outputs = outputs
        actions, destinations = outputs
        choice = (actions.argmax(1) * (destinations.argmax(1) + 1)).item()
        self.latencies.append((perf_counter_ns()-start)/1000)
        if not mask[choice]:
            raise RuntimeError("Masked action")
        return choice, "review" if mask[0] else "mandatory"
