"""Public controller catalog. Only registered factories cross the runner boundary."""
from dataclasses import asdict, dataclass
from typing import Callable

from junctioniq.common.catalog import NAMES, badges
from junctioniq.controllers import Action, Controller
from junctioniq.controllers.actuated import VehicleActuated, successors
from junctioniq.controllers.adaptive import Adaptive, AdaptiveConfig
from junctioniq.controllers.saturation import SaturationAware
from junctioniq.safety import Timing


class Cyclic:
    name = NAMES["cyclic"]

    def decide(self, observation):
        s = observation.signal
        if s.green and s.green_s >= 20:
            for other in successors(s.green):
                if observation.approaches[other].vehicles:
                    return Action.request(other)
        return Action.HOLD


@dataclass(frozen=True)
class Entry:
    name: str
    description: str
    category: str
    factory: Callable[[], Controller] | None
    config: dict
    diagnostics: tuple[str, ...]
    live: bool = True
    timing: Timing = Timing()

    def public(self, key):
        supervised = self.factory is not None
        return dict(id=key, name=self.name, badges=badges(key), description=self.description, category=self.category,
                    networks=["extended"] if supervised else ["extended", "legacy"],
                    supervised=supervised, timing=asdict(self.timing) if supervised else None,
                    config=self.config, diagnostics=self.diagnostics, live=self.live)


REGISTRY = {
    "native": Entry(NAMES["native"], "Scheduled green phases in clockwise order.", "scheduled",
                    None, dict(green=20, yellow=3, all_red=6), ("schedule",)),
    "actuated": Entry(NAMES["actuated"], "Extend on presence and switch after a passage gap.",
                      "responsive", VehicleActuated, dict(gap_s=3), ("gap", "presence", "service")),
    "adaptive": Entry(NAMES["adaptive"], "Balance queue pressure, waiting and arrivals.",
                      "responsive", Adaptive, asdict(AdaptiveConfig()), ("scores", "flow", "service")),
    "saturation": Entry(NAMES["saturation"], "Protect productive greens under sustained competing demand.",
                        "experimental", SaturationAware, asdict(AdaptiveConfig()),
                        ("scores", "flow", "service", "budget"), timing=Timing(interval=1)),
    "cyclic": Entry(NAMES["cyclic"], "Skip empty directions after 20 seconds of green.",
                    "research", Cyclic, dict(green=20), ("service",), False),
}
