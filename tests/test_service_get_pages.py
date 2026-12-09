from datetime import datetime, timezone
from decimal import Decimal

from fastapi.testclient import TestClient

from els_boka_direct.api.schemas import AvailableSlot, Booking
from els_boka_direct.client.els_client import ELSClient
from els_boka_direct.main import create_app
from els_boka_direct.models.balance import Balance
from els_boka_direct.models.machine import Machine, MachineType
from els_boka_direct.scraper.login_page import LoginPageResult
from els_boka_direct.services.service import ELSService


class FakeELSClient(ELSClient):
    def __init__(self) -> None:
        self.calls: list[str] = []
        self.machine = Machine(
            name="Vask 1",
            machine_type=MachineType.WASHER,
            state_label="Ledig",
            status_text="Vask 1 er ledig",
            booked_by_me=False,
        )
        self.booking = Booking(
            booking_id="booking-1",
            machine_name="Vask 1",
            starts_at=datetime(2026, 12, 10, 10, tzinfo=timezone.utc),
            ends_at=datetime(2026, 12, 10, 10, 45, tzinfo=timezone.utc),
            status="confirmed",
        )
        self.slot = AvailableSlot(
            starts_at=self.booking.starts_at,
            ends_at=self.booking.ends_at,
        )

    async def login(self, _username: str, _password: str) -> LoginPageResult:
        return LoginPageResult(authenticated=True)

    async def get_machines(self) -> list[Machine]:
        self.calls.append("machines")
        return [self.machine]

    async def get_booking_page(self) -> list[AvailableSlot]:
        self.calls.append("booking_page")
        return [self.slot]

    async def get_balance(self) -> Balance:
        self.calls.append("balance")
        return Balance(
            current_balance=Decimal("10.00"),
            transactions=(),
            has_previous_page=False,
            has_next_page=False,
        )

    async def get_my_page(self) -> list[Booking]:
        self.calls.append("my_page")
        return [self.booking]

    async def aclose(self) -> None:
        pass


def test_get_endpoints_use_service_and_els_page_methods() -> None:
    els_client = FakeELSClient()
    service = ELSService(client_factory=lambda: els_client)
    app = create_app(authentication_service=service)

    with TestClient(app) as client:
        login = client.post(
            "/api/v1/auth/login",
            json={"username": "user", "password": "password"},
        )
        token = login.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        assert client.get("/api/v1/machines", headers=headers).status_code == 200
        assert (
            client.get("/api/v1/machines/Vask%201", headers=headers).status_code
            == 200
        )
        assert (
            client.get(
                "/api/v1/machines/Vask%201/availability",
                params={
                    "start": "2026-12-10T09:00:00Z",
                    "end": "2026-12-10T11:00:00Z",
                },
                headers=headers,
            ).status_code
            == 200
        )
        assert client.get("/api/v1/balance", headers=headers).status_code == 200
        assert client.get("/api/v1/bookings", headers=headers).status_code == 200
        assert (
            client.get("/api/v1/bookings/booking-1", headers=headers).status_code
            == 200
        )

    assert els_client.calls == [
        "machines",
        "machines",
        "machines",
        "booking_page",
        "balance",
        "my_page",
        "my_page",
    ]
