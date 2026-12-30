"""Public traffic contract. No simulator imports or vehicle identifiers."""

from dataclasses import asdict, dataclass
import json

DIRECTIONS = ("north", "east", "south", "west")


@dataclass(frozen=True)
class Detection:
    """Aggregate near-stop occupancy and last observed passage, in simulation seconds."""
    near: int
    last_near_s: float | None
    last_passage_s: float | None


@dataclass(frozen=True)
class Flow:
    """Trailing ten-second measurements and continuous observed durations."""
    discharges: int
    last_discharge_s: float | None
    productive_s: float
    occupied_idle_s: float
    saturated: bool
    saturated_s: float
    demand_s: float
    red_demand_s: float
    since_service_s: float
    growth_vps: float
    coverage_m: float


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
    detection: Detection | None = None
    flow: Flow | None = None
    lane_discharges: tuple[int, ...] = ()
    lane_saturated: tuple[bool, ...] = ()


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
