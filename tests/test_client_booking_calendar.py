import asyncio
from datetime import date, datetime
from pathlib import Path
from urllib.parse import parse_qs

import httpx
import pytest
from bs4 import BeautifulSoup
from bs4.element import Tag

from els_boka_direct.api.schemas import CalendarSlot
from els_boka_direct.client.els_client import ELSClient, ELSClientError
from els_boka_direct.models.machine import Machine, MachineType
from els_boka_direct.scraper.booking_page import (
    BookingPageParseError,
    parse_booking_calendar_page,
)


WORKSPACE = Path(__file__).resolve().parents[1]
CALENDAR_PAGE = (
    WORKSPACE / "samples" / "booking_calendar.html"
).read_text(encoding="utf-8")
MY_PAGE = (WORKSPACE / "samples" / "my_page.html").read_text(encoding="utf-8")
MACHINE_SELECTION_PAGE = (
    WORKSPACE / "samples" / "machine_booking_selection.html"
).read_text(encoding="utf-8")
LOGIN_PAGE = (WORKSPACE / "samples" / "login.html").read_text(encoding="utf-8")
MACHINES_PAGE = (WORKSPACE / "samples" / "sample.html").read_text(encoding="utf-8")
ERROR_INFO_PAGE = """
<html>
  <span id="lblErrorMsg">Ingen kontakt med systemet. Kontakta systemansvarig.</span>
  <a id="lnkStartpage" href="../Default.aspx">Gå till startsidan</a>
</html>
"""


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


def test_calendar_page_infers_dates_from_first_heading() -> None:
    soup = BeautifulSoup(CALENDAR_PAGE, "html.parser")
    for index in range(1, 7):
        heading = soup.find(id=f"lbCalendarDag{index}")
        if not isinstance(heading, Tag):
            raise AssertionError("Calendar day is missing from sample")
        heading.clear()

    page = parse_booking_calendar_page(str(soup), date.today().year)

    assert page.first_date == date(date.today().year, 12, 10)
    assert page.last_date == date(date.today().year, 12, 16)
    assert {
        slot.starts_at.date() for slot in page.slots
    } == {
        date(date.today().year, 12, day) for day in range(10, 17)
    }


def test_calendar_page_error_includes_first_heading_text() -> None:
    soup = BeautifulSoup(CALENDAR_PAGE, "html.parser")
    heading = soup.find(id="lbCalendarDag0")
    if not isinstance(heading, Tag):
        raise AssertionError("Calendar day is missing from sample")
    heading.clear()
    heading.append("Fre")

    with pytest.raises(BookingPageParseError) as error:
        parse_booking_calendar_page(str(soup), date.today().year)
    assert "lbCalendarDag0" in str(error.value)
    assert ">Fre</span>" in str(error.value)


def test_get_calendar_slots_saves_failed_response_to_log_html(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    soup = BeautifulSoup(CALENDAR_PAGE, "html.parser")
    heading = soup.find(id="lbCalendarDag0")
    if not isinstance(heading, Tag):
        raise AssertionError("Calendar day is missing from sample")
    heading.clear()
    failed_response = str(soup)
    monkeypatch.chdir(tmp_path)

    def handle_request(request: httpx.Request) -> httpx.Response:
        if request.method == "GET":
            return httpx.Response(200, text=MY_PAGE, request=request)
        return httpx.Response(200, text=failed_response, request=request)

    async def run() -> None:
        client = ELSClient(
            base_url="https://els.test",
            transport=httpx.MockTransport(handle_request),
        )
        try:
            await client.get_calendar_slots()
        finally:
            await client.aclose()

    with pytest.raises(BookingPageParseError):
        asyncio.run(run())

    assert (tmp_path / "log.html").read_text(encoding="utf-8") == failed_response


def test_get_calendar_slots_returns_current_and_next_calendar_page() -> None:
    requests: list[httpx.Request] = []

    def handle_request(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if request.method == "GET":
            html = MY_PAGE
        elif request.url.path.endswith("BookingMain.aspx"):
            html = CALENDAR_PAGE
        else:
            html = NEXT_CALENDAR_PAGE
        return httpx.Response(200, text=html, request=request)

    async def run() -> list[CalendarSlot]:
        client = ELSClient(
            base_url="https://els.test",
            transport=httpx.MockTransport(handle_request),
        )
        try:
            return await client.get_calendar_slots()
        finally:
            await client.aclose()

    slots = asyncio.run(run())

    assert len(slots) == 84
    assert slots[0].starts_at == datetime(date.today().year, 12, 10, 7, 45)
    assert slots[42].starts_at == datetime(date.today().year, 12, 17, 7, 45)
    assert [request.method for request in requests] == ["GET", "POST", "POST"]
    booking_fields = parse_qs(requests[1].content.decode())
    assert booking_fields["__EVENTTARGET"] == ["ctl00$LinkBooking"]
    calendar_fields = parse_qs(requests[2].content.decode())
    assert calendar_fields[
        "ctl00$ContentPlaceHolder1$btCalendarNext"
    ] == [">>"]


def test_get_calendar_slots_rebuilds_postback_after_reauthentication() -> None:
    requests: list[httpx.Request] = []
    next_post_count = 0

    def handle_request(request: httpx.Request) -> httpx.Response:
        nonlocal next_post_count
        requests.append(request)

        if request.url.path.endswith("BookingMain.aspx"):
            if request.method == "GET":
                return httpx.Response(200, text=MY_PAGE, request=request)
            return httpx.Response(200, text=CALENDAR_PAGE, request=request)

        if request.url.path.endswith("BookingCalendar.aspx"):
            fields = parse_qs(request.content.decode())
            next_post_count += 1
            if request.headers.get("cookie") != "els_session=restored":
                return httpx.Response(200, text=LOGIN_PAGE, request=request)
            if next_post_count == 2:
                return httpx.Response(
                    302,
                    headers={"location": "/DB0085/ErrorPages/ErrorInfoPage.aspx"},
                    request=request,
                )
            return httpx.Response(200, text=NEXT_CALENDAR_PAGE, request=request)

        if request.url.path == "/DB0085/Default.aspx":
            if request.method == "GET":
                return httpx.Response(
                    200,
                    text=LOGIN_PAGE,
                    headers={"set-cookie": "els_session=restored; Path=/"},
                    request=request,
                )
            return httpx.Response(200, text=MACHINES_PAGE, request=request)

        if request.url.path == "/DB0085/ErrorPages/ErrorInfoPage.aspx":
            return httpx.Response(200, text=ERROR_INFO_PAGE, request=request)

        raise AssertionError(f"Unexpected request: {request.method} {request.url}")

    async def run() -> list[CalendarSlot]:
        client = ELSClient(
            base_url="https://els.test",
            els_username="test-user",
            els_password="test-password",
            transport=httpx.MockTransport(handle_request),
        )
        try:
            return await client.get_calendar_slots()
        finally:
            await client.aclose()

    slots = asyncio.run(run())

    assert len(slots) == 84
    assert [request.url.path for request in requests].count(
        "/DB0085/Booking/BookingMain.aspx"
    ) == 4
    assert next_post_count == 3


def test_get_calendar_slots_reports_error_info_after_rebuilding_postback(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.chdir(tmp_path)

    def handle_request(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("BookingMain.aspx"):
            if request.method == "GET":
                return httpx.Response(200, text=MY_PAGE, request=request)
            return httpx.Response(200, text=CALENDAR_PAGE, request=request)

        if request.url.path.endswith("BookingCalendar.aspx"):
            return httpx.Response(
                302,
                headers={"location": "/DB0085/ErrorPages/ErrorInfoPage.aspx"},
                request=request,
            )

        if request.url.path == "/DB0085/ErrorPages/ErrorInfoPage.aspx":
            return httpx.Response(200, text=ERROR_INFO_PAGE, request=request)

        raise AssertionError(f"Unexpected request: {request.method} {request.url}")

    async def run() -> list[CalendarSlot]:
        client = ELSClient(
            base_url="https://els.test",
            transport=httpx.MockTransport(handle_request),
        )
        try:
            return await client.get_calendar_slots()
        finally:
            await client.aclose()

    with pytest.raises(ELSClientError, match="ErrorInfo page"):
        asyncio.run(run())

    assert "Ingen kontakt med systemet" in (
        tmp_path / "log.html"
    ).read_text(encoding="utf-8")


def test_get_calendar_slots_reports_disabled_calendar_slots() -> None:
    def handle_request(request: httpx.Request) -> httpx.Response:
        if request.method == "GET":
            html = MY_PAGE
        elif request.url.path.endswith("BookingMain.aspx"):
            html = CALENDAR_PAGE
        else:
            html = NEXT_CALENDAR_PAGE
        return httpx.Response(200, text=html, request=request)

    async def run() -> list[CalendarSlot]:
        client = ELSClient(
            base_url="https://els.test",
            transport=httpx.MockTransport(handle_request),
        )
        try:
            return await client.get_calendar_slots()
        finally:
            await client.aclose()

    slots = asyncio.run(run())
    assert len(slots) == 84
    assert all(not slot.available for slot in slots[:6])


def test_get_available_machines_posts_the_slot_and_parses_machine_options() -> None:
    requests: list[httpx.Request] = []

    def handle_request(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if request.method == "GET":
            html = MY_PAGE
        elif request.url.path.endswith("BookingMain.aspx"):
            html = CALENDAR_PAGE
        else:
            html = MACHINE_SELECTION_PAGE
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
    assert [request.method for request in requests] == ["GET", "POST", "POST"]
    booking_fields = parse_qs(requests[1].content.decode())
    assert booking_fields["__EVENTTARGET"] == ["ctl00$LinkBooking"]
    submitted_fields = parse_qs(requests[2].content.decode())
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
