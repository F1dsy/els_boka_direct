"""HTTP client for ELS Boka Direkt."""

from urllib.parse import urlencode, urljoin

import httpx

from els_boka_direct.client.webforms import (
    FormFields,
    WebFormsParseError,
    parse_webforms_form,
)
from els_boka_direct.core.config import get_settings
from els_boka_direct.scraper.login_page import LoginPageResult, parse_login_page

from els_boka_direct.models.machine import Machine
from els_boka_direct.scraper.status_page import parse_status_page
from els_boka_direct.scraper.balance_page import parse_balance_page
from els_boka_direct.scraper.my_page_page import parse_my_page_page
from els_boka_direct.scraper.booking_page import parse_booking_page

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
        *,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._base_url = (base_url or get_settings().els_boka_base_url).rstrip(
            "/"
        ) + "/"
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

    async def login(self, username: str, password: str) -> LoginPageResult:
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
                USERNAME_FIELD: username,
                PASSWORD_FIELD: password,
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

    async def get_balance(self):
        response = await self._request(
            "GET",
            urljoin(self._base_url, BALANCE_PAGE_PATH),
        )
        return parse_balance_page(response.text)

    async def get_my_page(self):
        response = await self._request(
            "GET",
            urljoin(self._base_url, MY_PAGE_PATH),
        )
        return parse_my_page_page(response.text)

    async def get_booking_page(self):
        response = await self._request(
            "GET",
            urljoin(self._base_url, BOOKING_PAGE_PATH),
        )
        return parse_booking_page(response.text)

    async def aclose(self) -> None:
        await self._http.aclose()
