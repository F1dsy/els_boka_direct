import asyncio
from datetime import date, time

from els_boka_direct.api.schemas import Booking as APIBooking
from els_boka_direct.client.els_client import ELSClient
from els_boka_direct.models.booking import Booking
from els_boka_direct.models.machine import Machine, MachineType
from els_boka_direct.scraper.login_page import LoginPageResult
from els_boka_direct.services.service import ELSService


class FakeELSClient(ELSClient):
    def __init__(self) -> None:
        self.booking = Booking(
            machine=Machine(
                name="Vask 3",
                machine_type=MachineType.WASHER,
                state_label=None,
                status_text=None,
                booked_by_me=True,
            ),
            date=date(2026, 12, 12),
            timeslot=(time(10, 0), time(12, 0)),
        )

    async def login(self, _username: str, _password: str) -> LoginPageResult:
        return LoginPageResult(authenticated=True)

    async def get_my_page(self) -> list[Booking]:
        return [self.booking]

    async def aclose(self) -> None:
        pass


def test_get_booking_matches_generated_booking_id() -> None:
    async def run() -> APIBooking | None:
        client = FakeELSClient()
        service = ELSService(client_factory=lambda: client)
        session = await service.login("user", "password")
        return await service.get_booking(
            session.access_token,
            "id:Vask 3:2026-12-12:10",
        )

    booking = asyncio.run(run())

    assert booking == APIBooking(
        booking_id="id:Vask 3:2026-12-12:10",
        machine_name="Vask 3",
        timeslot=(time(10, 0), time(12, 0)),
        date=date(2026, 12, 12),
    )


def test_get_booking_returns_none_when_id_does_not_match() -> None:
    async def run() -> APIBooking | None:
        client = FakeELSClient()
        service = ELSService(client_factory=lambda: client)
        session = await service.login("user", "password")
        return await service.get_booking(session.access_token, "missing")

    booking = asyncio.run(run())

    assert booking is None
