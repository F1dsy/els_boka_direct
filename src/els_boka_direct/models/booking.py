"""Booking data from My Page page"""

from dataclasses import dataclass
from datetime import date, time
from els_boka_direct.models.machine import Machine


@dataclass(frozen=True, slots=True)
class Booking:
    """One washer or dryer listed on the status page."""

    machine: Machine
    date: date
    timeslot: tuple[time, time]
    cancel_button_name: str | None = None
    cancel_button_value: str | None = None

    @property
    def booking_id(self) -> str:
        return (
            f"id:{self.machine.name}:{self.date.isoformat()}:"
            f"{self.timeslot[0].hour}"
        )
