"""HTTP client for ELS Boka Direkt."""

from datetime import date, timedelta
from urllib.parse import urlencode, urljoin

from bs4 import BeautifulSoup, Tag
import httpx

from els_boka_direct.api.schemas import CalendarSlot
from els_boka_direct.client.webforms import (
    FormFields,
    WebFormsParseError,
    parse_webforms_form,
)
from els_boka_direct.core.config import get_settings
from els_boka_direct.models.balance import Balance
from els_boka_direct.models.booking import Booking
from els_boka_direct.scraper.login_page import LoginPageResult, parse_login_page

from els_boka_direct.models.machine import Machine
from els_boka_direct.scraper.status_page import parse_status_page
from els_boka_direct.scraper.balance_page import parse_balance_page
from els_boka_direct.scraper.my_page_page import parse_my_page_page
from els_boka_direct.scraper.booking_page import (
    BookingCalendarPage,
    BookingCalendarSlot,
    BookingPageParseError,
    parse_booking_calendar_page,
    parse_booking_page,
)

LOGIN_PAGE_PATH = "/DB0085/Default.aspx"
STATUS_PAGE_PATH = "/DB0085/Machine/MachineGroupStat.aspx"
BALANCE_PAGE_PATH = "/DB0085/ELS_DEB/LoadBalance.aspx"
MY_PAGE_PATH = "/DB0085/Booking/BookingMain.aspx"
BOOKING_PAGE_PATH = "/DB0085/Booking/BookingCalendar.aspx"

LOGIN_EVENT_TARGET = "ctl00$ContentPlaceHolder1$btOK"
USERNAME_FIELD = "ctl00$ContentPlaceHolder1$tbUsername"
PASSWORD_FIELD = "ctl00$ContentPlaceHolder1$tbPassword"


class ELSClientError(RuntimeError):
    """Raised when an ELS HTTP request fails."""


class ELSClient:
    """An authenticated ELS HTTP session backed by an httpx cookie jar."""

    def __init__(
        self,
        base_url: str | None = None,
        els_username: str | None = None,
        els_password: str | None = None,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._base_url = (base_url or get_settings().els_boka_base_url).rstrip(
            "/"
        ) + "/"

        self._username = els_username or get_settings().els_boka_username
        self._password = els_password or get_settings().els_boka_password

        self._http = httpx.AsyncClient(
            follow_redirects=True,
            timeout=20.0,
            transport=transport,
        )

    async def _request(
        self,
        method: str,
        url: str,
        *,
        data: FormFields | None = None,
    ) -> httpx.Response:
        try:
            if data is None:
                response = await self._http.request(method, url)
            else:
                response = await self._http.request(
                    method,
                    url,
                    content=urlencode(data),
                    headers={"Content-Type": "application/x-www-form-urlencoded"},
                )
            response.raise_for_status()
            return response
        except httpx.HTTPError as error:
            raise ELSClientError("Request to ELS Boka Direkt failed") from error

    async def login(self) -> LoginPageResult:
        """Submit the login form and inspect the response for login outcome."""
        login_url = urljoin(self._base_url, LOGIN_PAGE_PATH)
        login_page = await self._request("GET", login_url)
        form = parse_webforms_form(login_page.text)
        if form.method != "post":
            raise WebFormsParseError(
                f"Expected a POST login form, got {form.method.upper()}"
            )

        postback = form.prepare_postback(
            LOGIN_EVENT_TARGET,
            values={
                USERNAME_FIELD: self._username,
                PASSWORD_FIELD: self._password,
            },
        )
        post_url = urljoin(str(login_page.url), postback.action)
        response = await self._request(
            postback.method,
            post_url,
            data=postback.fields,
        )
        return parse_login_page(response.text)

    # ---- Get page information ----

    async def get_machines(self) -> list[Machine]:
        response = await self._request(
            "GET",
            urljoin(self._base_url, STATUS_PAGE_PATH),
        )
        return parse_status_page(response.text)

    async def get_balance(self) -> Balance:
        response = await self._request(
            "GET",
            urljoin(self._base_url, BALANCE_PAGE_PATH),
        )
        first_page = parse_balance_page(response.text)
        transactions = list(first_page.transactions)
        page = first_page

        while page.has_next_page:
            soup = BeautifulSoup(response.text, "html.parser")
            link = soup.find("a", id="hlNext")
            if not isinstance(link, Tag) or not link.get("href"):
                raise WebFormsParseError("Next balance page link is missing")

            form = parse_webforms_form(response.text)
            postback = form.prepare_postback_from_link(str(link["href"]))
            response = await self._request(
                postback.method,
                urljoin(str(response.url), postback.action),
                data=postback.fields,
            )

            page = parse_balance_page(response.text)
            transactions.extend(page.transactions)

        return Balance(
            current_balance=first_page.current_balance,
            transactions=tuple(transactions),
            has_previous_page=False,
            has_next_page=False,
        )

    async def get_my_page(self) -> list[Booking]:
        """Get My Page page contents. This includes the current bookings by the user."""
        response = await self._request(
            "GET",
            urljoin(self._base_url, MY_PAGE_PATH),
        )
        return parse_my_page_page(response.text)

    async def cancel_booking(self, booking_id: str) -> bool:
        """Cancel the booking with this ID using its row's submit control.
        It does this by clicking on the 'Afbestil' button on the My Page page"""
        page = await self._request(
            "GET",
            urljoin(self._base_url, MY_PAGE_PATH),
        )
        bookings = parse_my_page_page(page.text)
        matching_bookings = [item for item in bookings if item.booking_id == booking_id]
        if not matching_bookings:
            return False
        if len(matching_bookings) > 1:
            raise ELSClientError("Booking ID matches multiple bookings")
        booking = matching_bookings[0]
        if not booking.cancel_button_name or booking.cancel_button_value is None:
            raise WebFormsParseError("Booking cancellation button is missing")

        form = parse_webforms_form(page.text)
        if form.method != "post":
            raise WebFormsParseError(
                f"Expected a POST booking form, got {form.method.upper()}"
            )

        response = await self._request(
            form.method,
            urljoin(str(page.url), form.action),
            data=(
                *form.fields,
                (booking.cancel_button_name, booking.cancel_button_value),
            ),
        )
        remaining_bookings = parse_my_page_page(response.text)
        if any(item.booking_id == booking_id for item in remaining_bookings):
            raise ELSClientError("ELS Boka Direkt did not cancel the booking")
        return True

    async def _move_booking_calendar(
        self,
        response: httpx.Response,
        button_id: str,
    ) -> httpx.Response:
        soup = BeautifulSoup(response.text, "html.parser")
        button = soup.find("input", id=button_id)
        if not isinstance(button, Tag):
            raise BookingPageParseError(
                f"Calendar navigation button {button_id} is missing"
            )

        name = button.get("name")
        if not isinstance(name, str) or not name:
            raise BookingPageParseError("Calendar navigation button has no name")

        form = parse_webforms_form(response.text)
        if form.method != "post":
            raise WebFormsParseError(
                f"Expected a POST booking form, got {form.method.upper()}"
            )

        return await self._request(
            form.method,
            urljoin(str(response.url), form.action),
            data=(
                *form.fields,
                (name, str(button.get("value", ""))),
            ),
        )

    async def _get_calendar_page_for_date(
        self,
        target_date: date,
    ) -> tuple[httpx.Response, BookingCalendarPage]:
        response = await self._request(
            "GET",
            urljoin(self._base_url, BOOKING_PAGE_PATH),
        )
        page = parse_booking_calendar_page(response.text, date.today().year)

        while target_date < page.first_date:
            response = await self._move_booking_calendar(response, "btCalendarPrevious")
            previous_page_year = (page.first_date - timedelta(days=7)).year
            previous_page = parse_booking_calendar_page(
                response.text, previous_page_year
            )
            if previous_page.first_date >= page.first_date:
                raise BookingPageParseError("Previous calendar page did not move back")
            page = previous_page

        while target_date > page.last_date:
            response = await self._move_booking_calendar(response, "btCalendarNext")
            next_page_year = (page.first_date + timedelta(days=7)).year
            next_page = parse_booking_calendar_page(response.text, next_page_year)
            if next_page.first_date <= page.first_date:
                raise BookingPageParseError("Next calendar page did not move forward")
            page = next_page

        return response, page

    async def get_calendar_slots(
        self,
        start_date: date,
        end_date: date,
    ) -> list[CalendarSlot]:
        """Return calendar slots between the requested inclusive dates."""
        if end_date < start_date:
            raise ValueError("end_date must be on or after start_date")

        response, page = await self._get_calendar_page_for_date(start_date)
        slots: list[CalendarSlot] = []
        while True:
            slots.extend(
                CalendarSlot(
                    starts_at=slot.starts_at,
                    ends_at=slot.ends_at,
                    available=slot.available,
                )
                for slot in page.slots
                if start_date <= slot.starts_at.date() <= end_date
            )
            if page.last_date >= end_date:
                break

            response = await self._move_booking_calendar(response, "btCalendarNext")
            next_page_year = (page.first_date + timedelta(days=7)).year
            next_page = parse_booking_calendar_page(response.text, next_page_year)
            if next_page.first_date <= page.first_date:
                raise BookingPageParseError("Next calendar page did not move forward")
            page = next_page

        return slots

    async def get_available_machines(self, slot: CalendarSlot) -> list[Machine]:
        """Select a calendar slot and return the machines offered for it."""
        if not slot.available:
            return []

        response, page = await self._get_calendar_page_for_date(slot.starts_at.date())
        matching_slots = [
            item
            for item in page.slots
            if item.starts_at == slot.starts_at and item.ends_at == slot.ends_at
        ]
        if not matching_slots:
            raise ELSClientError("Requested calendar slot was not found")
        calendar_slot: BookingCalendarSlot = matching_slots[0]
        if not calendar_slot.available:
            return []
        if not calendar_slot.event_target or calendar_slot.event_argument is None:
            raise WebFormsParseError("Calendar slot postback is missing")

        form = parse_webforms_form(response.text)
        if form.method != "post":
            raise WebFormsParseError(
                f"Expected a POST booking form, got {form.method.upper()}"
            )
        postback = form.prepare_postback(
            calendar_slot.event_target,
            calendar_slot.event_argument,
        )
        selection_page = await self._request(
            postback.method,
            urljoin(str(response.url), postback.action),
            data=postback.fields,
        )
        return parse_booking_page(selection_page.text)

    async def get_booking_page(self) -> list[Machine]:
        response = await self._request(
            "GET",
            urljoin(self._base_url, BOOKING_PAGE_PATH),
        )
        return parse_booking_page(response.text)

    async def aclose(self) -> None:
        await self._http.aclose()
