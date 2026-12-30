"""Training-only incremental costs. Never passed to the encoder or policy."""
from dataclasses import dataclass
from math import isfinite


@dataclass(frozen=True)
class Reward:
    scale: float = 100.
    observed_only: bool = False

    def __post_init__(self):
        if not isfinite(self.scale) or self.scale < 1e-9:
            raise ValueError("Expected a finite scale >= 1e-9")


class Ledger:
    def __init__(self, config: Reward):
        self.config = config
        self.stopped = self.insertion = self.zone = 0.

    def sample(self, metrics, obs, dt):
        # Keep realized insertion delay and the outstanding balance together.
        stopped = sum(metrics.wait.values())
        insertion = sum(metrics.delay.values()) + sum(
            metrics.time - metrics.schedule[v] for v in metrics.pending)
        zone = dt * sum(a.queue for a in obs.approaches.values())
        if not all(map(isfinite, (stopped, insertion, zone))) or (
                stopped < self.stopped or insertion < self.insertion or zone < 0):
            raise ValueError("Invalid delay accounting")
        self.stopped, self.insertion = stopped, insertion
        self.zone += zone

    def balances(self):
        return self.stopped, self.insertion, self.zone

    def cost(self, before):
        stopped, insertion, zone = (v-b for v, b in zip(self.balances(), before))
        total = zone if self.config.observed_only else stopped + insertion
        return -total/self.config.scale, dict(stopped_s=stopped, insertion_s=insertion,
                                             zone_s=zone, cost_s=total)
