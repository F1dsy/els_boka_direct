"""BeautifulSoup parsers for ELS booking pages."""

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
import re

from bs4 import BeautifulSoup
from bs4.element import Tag

from els_boka_direct.client.webforms import WebFormsParseError, parse_postback_link
from els_boka_direct.models.machine import Machine, MachineType


class BookingPageParseError(ValueError):
    """Raised when the response is not a recognizable Booking page."""


@dataclass(frozen=True, slots=True)
class BookingCalendarSlot:
    starts_at: datetime
    ends_at: datetime
    available: bool
    event_target: str | None
    event_argument: str | None


@dataclass(frozen=True, slots=True)
class BookingCalendarPage:
    first_date: date
    last_date: date
    slots: tuple[BookingCalendarSlot, ...]


_MONTHS = {
    "jan": 1,
    "feb": 2,
    "mar": 3,
    "apr": 4,
    "maj": 5,
    "may": 5,
    "jun": 6,
    "jul": 7,
    "aug": 8,
    "sep": 9,
    "okt": 10,
    "oct": 10,
    "nov": 11,
    "dec": 12,
}
_SLOT_TITLE_PATTERN = re.compile(
    r"(\d{1,2}:\d{2})\s*-\s*(\d{1,2}:\d{2})\s*\(([^()]*)\)"
)
_SLOT_ID_PATTERN = re.compile(r"(\d+),(\d+),\d+,")


def _calendar_dates(soup: BeautifulSoup, year: int) -> tuple[date, ...]:
    month_element = soup.find(id="lbCalendarDatum")
    if not isinstance(month_element, Tag):
        raise BookingPageParseError("Calendar month is missing")

    month_name = month_element.get_text(strip=True).casefold()[:3]
    month = _MONTHS.get(month_name)
    if month is None:
        raise BookingPageParseError(f"Unrecognized calendar month: {month_name}")

    first_day_element = soup.find(id="lbCalendarDag0")

    if not isinstance(first_day_element, Tag):
        raise BookingPageParseError("Calendar day headings are missing")

    first_day_text = first_day_element.get_text(" ", strip=True)
    match = re.search(
        r"\b(\d{1,2})\b",
        first_day_text,
    )
    if match is None:
        raise BookingPageParseError(
            f"First calendar day heading has no day number: {first_day_element!r}"
        )

    try:
        first_date = date(year, month, int(match.group(1)))
    except ValueError as error:
        raise BookingPageParseError("Calendar contains an invalid date") from error

    return tuple(first_date + timedelta(days=index) for index in range(7))


def parse_booking_calendar_page(html: str, year: int) -> BookingCalendarPage:
    """Extract dated time slots and their Web Forms postback values."""
    soup = BeautifulSoup(html, "html.parser")
    dates = _calendar_dates(soup, year)
    slots: list[BookingCalendarSlot] = []

    for button in soup.find_all("input", title=True):
        if not isinstance(button, Tag):
            continue
        title = str(button.get("title", ""))
        match = _SLOT_TITLE_PATTERN.search(title)
        if match is None:
            continue

        element_id = str(button.get("id", ""))
        id_match = _SLOT_ID_PATTERN.fullmatch(element_id)
        if id_match is None:
            continue
        day_index = int(id_match.group(1))
        if day_index >= len(dates):
            raise BookingPageParseError("Calendar slot refers to an unknown day")

        try:
            start_time = time.fromisoformat(match.group(1))
            end_time = time.fromisoformat(match.group(2))
        except ValueError as error:
            raise BookingPageParseError(
                f"Unrecognized calendar slot: {title}"
            ) from error

        starts_at = datetime.combine(dates[day_index], start_time)
        ends_at = datetime.combine(dates[day_index], end_time)
        if ends_at <= starts_at:
            ends_at += timedelta(days=1)

        event_target: str | None = None
        event_argument: str | None = None
        onclick = button.get("onclick")
        if isinstance(onclick, str):
            try:
                event_target, event_argument = parse_postback_link(onclick)
            except WebFormsParseError as error:
                raise BookingPageParseError(
                    "Calendar slot has an invalid postback"
                ) from error

        status = match.group(3).strip().casefold()
        slots.append(
            BookingCalendarSlot(
                starts_at=starts_at,
                ends_at=ends_at,
                available=(not button.has_attr("disabled") and status == "ledigt"),
                event_target=event_target,
                event_argument=event_argument,
            )
        )

    if not slots:
        raise BookingPageParseError("Calendar contains no time slots")

    return BookingCalendarPage(
        first_date=dates[0],
        last_date=dates[-1],
        slots=tuple(slots),
    )


def parse_calendar_slot_booking_page(html: str) -> list[Machine]:
    """Extract available machines from an ELS machine-selection page."""
    soup = BeautifulSoup(html, "html.parser")
    if soup.find(id="lbMaskingruppValdtidRubrik") is None:
        print(html)
        raise BookingPageParseError("Machine selection page is not recognizable")

    machines: list[Machine] = []
    buttons = soup.select(
        'input[type="submit"][name^="ctl00$ContentPlaceHolder1$bt2Maskingrupp"]'
    )
    for button in buttons:
        if not isinstance(button, Tag) or button.has_attr("disabled"):
            continue
        name = str(button.get("value", "")).strip()
        if not name:
            raise BookingPageParseError("Machine selection button has no label")

        machine_type = (
            MachineType.DRYER
            if name.casefold().startswith(("tørretumbler", "toerretumbler"))
            else MachineType.WASHER
        )
        machines.append(
            Machine(
                name=name,
                machine_type=machine_type,
                state_label="Ledig",
                status_text=None,
                booked_by_me=False,
            )
        )

    return machines
