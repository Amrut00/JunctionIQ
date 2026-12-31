"""Offline student. Only causal public frames and the pending legal mask enter here."""
from time import perf_counter_ns

import numpy as np
import torch

from junctioniq.common.observations import Observation
from junctioniq.controllers import DetectorUnavailable
from junctioniq.controllers.adaptive import validate
from junctioniq.environment.expert_features import SensorHistory
from junctioniq.environment.features import Encoder
from training.imitation import Student, predictions


class StudentPolicy:
    def __init__(self, model: Student):
        self.model = model
        self.reset()

    def reset(self):
        self.encoder = Encoder()
        self.history = SensorHistory()
        self.vector = None
        self.review = False
        self.latencies = []

    def observe(self, obs: Observation):
        self.vector = None
        self.review = False
        self.encoder.track(obs)
        if obs.time_s % 1:
            return
        try:
            validate(obs)
            for a in obs.approaches.values():
                if (len(a.lane_discharges) != 3 or len(a.lane_saturated) != 3
                        or sum(a.lane_discharges) != a.flow.discharges
                        or any(type(n) is not int or n < 0 for n in a.lane_discharges)
                        or any(type(n) is not bool for n in a.lane_saturated)):
                    raise DetectorUnavailable
            base = self.encoder.encode(obs)
            extra = self.history.update(obs)
            if not base[20:84:21].all() or not np.isfinite(extra).all():
                raise DetectorUnavailable
            self.review = bool(extra[-2] or extra[-1] == 0)
            self.vector = np.concatenate((base, extra))
        except (DetectorUnavailable, TypeError, ValueError, AttributeError, KeyError):
            self.history = SensorHistory()

    @torch.inference_mode()
    def propose(self, mask: np.ndarray) -> tuple[int | None, str]:
        if self.vector is None or not mask.any():
            return None, "fallback"
        if mask.sum() == 1:
            return int(mask.argmax()), "single"
        if mask[0] and not self.review:
            return 0, "scheduled"
        start = perf_counter_ns()
        outputs = self.model(torch.from_numpy(self.vector[None, :self.model.width]),
                             torch.from_numpy(mask[None, :]))
        choice = predictions(outputs)[0].item()
        self.latencies.append((perf_counter_ns()-start)/1000)
        if not mask[choice]:
            raise RuntimeError("Masked action")
        return choice, "review" if mask[0] else "mandatory"
