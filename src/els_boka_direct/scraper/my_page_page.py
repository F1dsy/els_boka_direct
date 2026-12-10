"""BeautifulSoup parser for the ELS My Page page."""

import re
from datetime import date, time

from bs4 import BeautifulSoup
from bs4.element import Tag

from els_boka_direct.models.booking import Booking
from els_boka_direct.models.machine import Machine, MachineType


class MyPagePageParseError(ValueError):
    """Raised when the response is not a recognizable My Page page."""


def parse_my_page_page(html: str) -> list[Booking]:
    """Extract individual washers and dryers from an ELS My Page page response."""
    soup = BeautifulSoup(html, "html.parser")

    table = soup.select_one("#DataGridBookings")
    if not isinstance(table, Tag):
        raise MyPagePageParseError("Bookings table is missing")

    bookings = []
    for row in table.find_all("tr"):
        cells = row.find_all("td", recursive=False)
        if len(cells) < 5:
            continue

        cancel_button = row.select_one('input[type="submit"][name]')
        cancel_button_name = (
            str(cancel_button.get("name", "")).strip()
            if isinstance(cancel_button, Tag)
            else ""
        )
        cancel_button_value = (
            str(cancel_button.get("value", "")).strip()
            if isinstance(cancel_button, Tag)
            else ""
        )

        bookings.append(
            Booking(
                machine=Machine(
                    name=cells[1].get_text(" ", strip=True),
                    state_label=None,
                    status_text=None,
                    booked_by_me=True,
                    machine_type=MachineType.WASHER,
                ),
                date=_parse_booking_date(cells[0].get_text(" ", strip=True), 2026),
                timeslot=(
                    _parse_booking_time(cells[2].get_text(" ", strip=True)),
                    _parse_booking_time(cells[4].get_text(" ", strip=True)),
                ),
                cancel_button_name=cancel_button_name or None,
                cancel_button_value=cancel_button_value or None,
            )
        )

    return bookings


_MONTHS = {
    "jan": 1,
    "feb": 2,
    "mar": 3,
    "apr": 4,
    "may": 5,
    "maj": 5,
    "jun": 6,
    "jul": 7,
    "aug": 8,
    "sep": 9,
    "oct": 10,
    "okt": 10,
    "nov": 11,
    "dec": 12,
}


def _parse_booking_date(value: str, year: int) -> date:
    parts = value.split()
    if len(parts) < 3:
        raise MyPagePageParseError(f"Unrecognized booking date: {value}")

    day_text, month_text = parts[-2:]
    try:
        return date(year, _MONTHS[month_text.casefold().rstrip(".")], int(day_text))
    except (KeyError, ValueError) as error:
        raise MyPagePageParseError(f"Unrecognized booking date: {value}") from error


def _parse_booking_time(value: str) -> time:
    parts = value.split(":")
    if len(parts) != 2:
        raise MyPagePageParseError(f"Unrecognized booking time: {value}")

    hour_text, min_text = parts

    try:
        return time(int(hour_text), int(min_text))
    except (KeyError, ValueError) as error:
        raise MyPagePageParseError(f"Unrecognized booking time: {value}") from error
