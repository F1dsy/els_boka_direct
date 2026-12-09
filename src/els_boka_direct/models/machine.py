"""Normalized machine data from the ELS status page."""

from dataclasses import dataclass
from enum import StrEnum


class MachineType(StrEnum):
    WASHER = "washer"
    DRYER = "dryer"


@dataclass(frozen=True, slots=True)
class Machine:
    """One washer or dryer listed on the status page."""

    name: str
    machine_type: MachineType
    state_label: str | None
    status_text: str | None
    booked_by_me: bool | None
