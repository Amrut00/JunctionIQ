"""Public traffic contract. No simulator imports or vehicle identifiers."""

from dataclasses import asdict, dataclass
import json

DIRECTIONS = ("north", "east", "south", "west")


@dataclass(frozen=True)
class Approach:
    vehicles: int
    halting: int
    queue: int
    extent_m: float
    speed_mps: float
    mean_wait_s: float
    max_wait_s: float
    entries: int
    rate_vph: float
    lane_counts: tuple[int, ...]
    lane_queues: tuple[int, ...]


@dataclass(frozen=True)
class Signal:
    stage: str
    green: str | None
    colors: dict[str, str]
    elapsed_s: float
    green_s: float
    transitioning: bool


@dataclass(frozen=True)
class Observation:
    time_s: float
    source: str
    valid: bool
    missing: tuple[str, ...]
    approaches: dict[str, Approach]
    signal: Signal

    def to_json(self) -> str:
        return json.dumps(asdict(self), allow_nan=False, indent=2)
