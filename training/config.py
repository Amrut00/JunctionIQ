from dataclasses import dataclass
import math

SCENARIOS = ("low", "balanced", "heavy", "directional_imbalance", "morning_rush",
             "evening_rush", "sudden_surge", "near_saturation", "mixed_traffic", "uturn_heavy")


@dataclass(frozen=True)
class Config:
    hidden: tuple = (256, 256, 128)
    lr: float = .0003
    batch: int = 128
    capacity: int = 100_000
    warmup: int = 2000
    clip: float = 10
    frequency: int = 4
    sync: int = 1000
    initial: float = 1.
    final: float = .05
    decay: float = .8
    gamma: float = .995
    exact: bool = False
    budget: int = 5000
    seed: int = 42
    scenarios: tuple = SCENARIOS
    validation: tuple = ("balanced", "heavy", "near_saturation")
    validation_seed: int = 20000
    duration: int = 900
    evaluate: int = 5000
    checkpoint: int = 1000
    threads: int = 1
    algorithm: str = "dqn"

    def __post_init__(self):
        if self.algorithm not in ("dqn", "double_dqn"):
            raise ValueError("Unknown DQN algorithm")
        for name in ("hidden", "scenarios", "validation"):
            object.__setattr__(self, name, tuple(getattr(self, name)))
        for group in (self.scenarios, self.validation):
            if not group or len(set(group)) != len(group) or set(group)-set(SCENARIOS):
                raise ValueError("Expected distinct training profiles")
        for n in (*self.hidden, self.batch, self.capacity, self.warmup, self.frequency, self.sync,
                  self.budget, self.duration, self.evaluate, self.checkpoint, self.threads):
            if type(n) is not int or n < 1:
                raise ValueError("Expected positive integer settings")
        if (not self.hidden or not self.batch <= self.warmup <= self.capacity
                or not 0 <= self.final <= self.initial <= 1 or not 0 < self.decay <= 1
                or not 0 < self.gamma <= 1 or not 20000 <= self.validation_seed < 21000
                or not all(math.isfinite(v) and v > 0 for v in (self.lr, self.clip))):
            raise ValueError("Invalid learner configuration")

    def epsilon(self, steps):
        return max(self.final, self.initial-(self.initial-self.final)*steps/(self.budget*self.decay))
