"""Policy boundary. Only the simulation worker may interact with TraCI."""
from enum import StrEnum
from typing import Protocol

from junctioniq.common.observations import Observation


class Action(StrEnum):
    HOLD = "HOLD"
    REQUEST_NORTH = "REQUEST_NORTH"
    REQUEST_EAST = "REQUEST_EAST"
    REQUEST_SOUTH = "REQUEST_SOUTH"
    REQUEST_WEST = "REQUEST_WEST"

    @property
    def side(self) -> str | None:
        return None if self == Action.HOLD else self.value[8:].lower()

    @classmethod
    def request(cls, side: str):
        return cls("REQUEST_" + side.upper())


class DetectorUnavailable(Exception):
    """An optional detector required by this policy is unavailable."""


class Controller(Protocol):
    name: str

    def decide(self, observation: Observation) -> Action: ...
