import asyncio
from pathlib import Path
from urllib.parse import parse_qs

import httpx
import pytest

from els_boka_direct.client.els_client import ELSClient, ELSClientError


WORKSPACE = Path(__file__).resolve().parents[1]
SAMPLE_PAGE = (WORKSPACE / "samples" / "my_page.html").read_text(encoding="utf-8")
EMPTY_BOOKINGS_PAGE = """
<html>
  <form id="form1" method="post" action="./BookingMain.aspx"></form>
  <table id="DataGridBookings"></table>
</html>
"""


def test_cancel_booking_submits_the_matching_button_and_checks_result() -> None:
    requests: list[httpx.Request] = []

    def handle_request(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        html = SAMPLE_PAGE if request.method == "GET" else EMPTY_BOOKINGS_PAGE
        return httpx.Response(200, text=html, request=request)

    async def run() -> bool:
        client = ELSClient(
            base_url="https://els.test",
            transport=httpx.MockTransport(handle_request),
        )
        try:
            return await client.cancel_booking("id:Vask 3:2026-12-12:10")
        finally:
            await client.aclose()

    assert asyncio.run(run())
    assert [request.method for request in requests] == ["GET", "POST"]
    submitted_fields = parse_qs(requests[1].content.decode())
    assert submitted_fields[
        "ctl00$ContentPlaceHolder1$DataGridBookings$ctl02$ctl00"
    ] == ["Afbestille"]
    assert "__VIEWSTATE" in submitted_fields


def test_cancel_booking_returns_false_when_booking_is_missing() -> None:
    requests: list[httpx.Request] = []
    empty_page = """
    <html>
      <form id="form1" method="post" action="./BookingMain.aspx"></form>
      <table id="DataGridBookings"></table>
    </html>
    """

    def handle_request(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, text=empty_page, request=request)

    async def run() -> bool:
        client = ELSClient(
            base_url="https://els.test",
            transport=httpx.MockTransport(handle_request),
        )
        try:
            return await client.cancel_booking("missing")
        finally:
            await client.aclose()

    assert not asyncio.run(run())
    assert [request.method for request in requests] == ["GET"]


def test_cancel_booking_rejects_an_ambiguous_booking_id() -> None:
    requests: list[httpx.Request] = []
    ambiguous_page = """
    <html>
      <form id="form1" method="post" action="./BookingMain.aspx"></form>
      <table id="DataGridBookings">
        <tr><td>Lørdag 12 Dec</td><td>Vask 3</td><td>10:00</td><td>-</td><td>12:00</td><td><input type="submit" name="cancel1" value="Afbestille"></td></tr>
        <tr><td>Lørdag 12 Dec</td><td>Vask 3</td><td>10:30</td><td>-</td><td>12:30</td><td><input type="submit" name="cancel2" value="Afbestille"></td></tr>
      </table>
    </html>
    """

    def handle_request(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, text=ambiguous_page, request=request)

    async def run() -> None:
        client = ELSClient(
            base_url="https://els.test",
            transport=httpx.MockTransport(handle_request),
        )
        try:
            await client.cancel_booking("id:Vask 3:2026-12-12:10")
        finally:
            await client.aclose()

    with pytest.raises(ELSClientError, match="multiple bookings"):
        asyncio.run(run())
    assert [request.method for request in requests] == ["GET"]
