import asyncio
from datetime import date, datetime
from pathlib import Path
from urllib.parse import parse_qs

import httpx
from bs4 import BeautifulSoup
from bs4.element import Tag

from els_boka_direct.api.schemas import CalendarSlot
from els_boka_direct.client.els_client import ELSClient
from els_boka_direct.models.machine import Machine, MachineType


WORKSPACE = Path(__file__).resolve().parents[1]
CALENDAR_PAGE = (
    WORKSPACE / "samples" / "booking_calendar.html"
).read_text(encoding="utf-8")
MACHINE_SELECTION_PAGE = (
    WORKSPACE / "samples" / "machine_booking_selection.html"
).read_text(encoding="utf-8")


def _next_calendar_page() -> str:
    soup = BeautifulSoup(CALENDAR_PAGE, "html.parser")
    month = soup.find(id="lbCalendarDatum")
    if not isinstance(month, Tag):
        raise AssertionError("Calendar month is missing from sample")
    month.string = "Dec"

    for index, (weekday, day) in enumerate(
        zip(
            ("Tor", "Fre", "Lør", "Søn", "Man", "Tir", "Ons"),
            range(17, 24),
            strict=True,
        )
    ):
        heading = soup.find(id=f"lbCalendarDag{index}")
        if not isinstance(heading, Tag):
            raise AssertionError("Calendar day is missing from sample")
        heading.clear()
        heading.append(weekday)
        heading.append(soup.new_tag("br"))
        heading.append(str(day))

    return str(soup)


NEXT_CALENDAR_PAGE = _next_calendar_page()


def test_get_calendar_slots_returns_only_the_requested_date() -> None:
    requests: list[httpx.Request] = []

    def handle_request(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, text=CALENDAR_PAGE, request=request)

    async def run() -> list[CalendarSlot]:
        client = ELSClient(
            base_url="https://els.test",
            transport=httpx.MockTransport(handle_request),
        )
        try:
            return await client.get_calendar_slots(
                date(2026, 12, 12),
                date(2026, 12, 12),
            )
        finally:
            await client.aclose()

    slots = asyncio.run(run())

    assert len(slots) == 6
    assert all(slot.starts_at.date() == date(2026, 12, 12) for slot in slots)
    assert all(slot.available for slot in slots)
    assert slots[0].starts_at == datetime(2026, 12, 12, 7, 45)
    assert slots[0].ends_at == datetime(2026, 12, 12, 10)
    assert [request.method for request in requests] == ["GET"]


def test_get_calendar_slots_navigates_to_the_requested_week() -> None:
    requests: list[httpx.Request] = []

    def handle_request(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        html = CALENDAR_PAGE if request.method == "GET" else NEXT_CALENDAR_PAGE
        return httpx.Response(200, text=html, request=request)

    async def run() -> list[CalendarSlot]:
        client = ELSClient(
            base_url="https://els.test",
            transport=httpx.MockTransport(handle_request),
        )
        try:
            return await client.get_calendar_slots(
                date(2026, 12, 18),
                date(2026, 12, 18),
            )
        finally:
            await client.aclose()

    slots = asyncio.run(run())

    assert len(slots) == 6
    assert all(slot.starts_at.date() == date(2026, 12, 18) for slot in slots)
    assert [request.method for request in requests] == ["GET", "POST"]
    submitted_fields = parse_qs(requests[1].content.decode())
    assert submitted_fields[
        "ctl00$ContentPlaceHolder1$btCalendarNext"
    ] == [">>"]


def test_get_calendar_slots_reports_disabled_calendar_slots() -> None:
    def handle_request(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text=CALENDAR_PAGE, request=request)

    async def run() -> list[CalendarSlot]:
        client = ELSClient(
            base_url="https://els.test",
            transport=httpx.MockTransport(handle_request),
        )
        try:
            return await client.get_calendar_slots(
                date(2026, 12, 10),
                date(2026, 12, 10),
            )
        finally:
            await client.aclose()

    slots = asyncio.run(run())

    assert len(slots) == 6
    assert all(not slot.available for slot in slots)


def test_get_available_machines_posts_the_slot_and_parses_machine_options() -> None:
    requests: list[httpx.Request] = []

    def handle_request(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        html = (
            CALENDAR_PAGE
            if request.method == "GET"
            else MACHINE_SELECTION_PAGE
        )
        return httpx.Response(200, text=html, request=request)

    slot = CalendarSlot(
        starts_at=datetime(2026, 12, 12, 7, 45),
        ends_at=datetime(2026, 12, 12, 10),
        available=True,
    )

    async def run() -> list[Machine]:
        client = ELSClient(
            base_url="https://els.test",
            transport=httpx.MockTransport(handle_request),
        )
        try:
            return await client.get_available_machines(slot)
        finally:
            await client.aclose()

    machines = asyncio.run(run())

    assert [machine.name for machine in machines] == ["Vask 1", "Vask 2", "Vask 3"]
    assert all(machine.machine_type == MachineType.WASHER for machine in machines)
    assert [request.method for request in requests] == ["GET", "POST"]
    submitted_fields = parse_qs(requests[1].content.decode())
    assert submitted_fields["__EVENTTARGET"] == ["BookPass2,1,1,"]
    assert submitted_fields["__EVENTARGUMENT"] == ["2,1,1,"]
    assert "__VIEWSTATE" in submitted_fields


def test_get_available_machines_does_not_submit_unavailable_slot() -> None:
    requests: list[httpx.Request] = []

    def handle_request(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, text=CALENDAR_PAGE, request=request)

    slot = CalendarSlot(
        starts_at=datetime(2026, 12, 10, 7, 45),
        ends_at=datetime(2026, 12, 10, 10),
        available=False,
    )

    async def run() -> list[Machine]:
        client = ELSClient(
            base_url="https://els.test",
            transport=httpx.MockTransport(handle_request),
        )
        try:
            return await client.get_available_machines(slot)
        finally:
            await client.aclose()

    assert asyncio.run(run()) == []
    assert requests == []
