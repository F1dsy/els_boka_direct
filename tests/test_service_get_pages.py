from datetime import date, datetime, time
from decimal import Decimal

from fastapi.testclient import TestClient

from els_boka_direct.api.schemas import CalendarSlot
from els_boka_direct.client.els_client import ELSClient
from els_boka_direct.main import create_app
from els_boka_direct.models.balance import Balance
from els_boka_direct.models.booking import Booking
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
            machine=self.machine,
            date=date(2026, 12, 10),
            timeslot=(time(10, 0), time(10, 45)),
        )

    async def login(self) -> LoginPageResult:
        return LoginPageResult(authenticated=True)

    async def get_machines(self) -> list[Machine]:
        self.calls.append("machines")
        return [self.machine]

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

    async def get_calendar_slots(self) -> list[CalendarSlot]:
        self.calls.append("calendar")
        return [
            CalendarSlot(
                starts_at=datetime(2026, 12, 12, 7, 45),
                ends_at=datetime(2026, 12, 12, 10),
                available=True,
            )
        ]

    async def get_available_machines(self, slot: CalendarSlot) -> list[Machine]:
        self.calls.append("available_machines")
        return [self.machine] if slot.available else []

    async def aclose(self) -> None:
        pass


def test_get_endpoints_use_service_and_els_page_methods() -> None:
    els_client = FakeELSClient()
    service = ELSService(client_factory=lambda: els_client)
    app = create_app(els_service=service)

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
        assert client.get("/api/v1/balance", headers=headers).status_code == 200
        assert client.get("/api/v1/bookings", headers=headers).status_code == 200
        assert (
            client.get(
                "/api/v1/bookings/id:Vask%201:2026-12-10:10", headers=headers
            ).status_code
            == 200
        )
        calendar = client.get(
            "/api/v1/calendar",
            headers=headers,
        )
        assert calendar.status_code == 200
        assert calendar.json()[0]["available"] is True

        available_machines = client.get(
            "/api/v1/calendar/",
            params={
                "starts_at": "2026-12-12T07:45:00",
                "ends_at": "2026-12-12T10:00:00",
            },
            headers=headers,
        )
        assert available_machines.status_code == 200
        assert available_machines.json()[0]["name"] == "Vask 1"
        invalid_slot = client.get(
            "/api/v1/calendar/",
            params={
                "starts_at": "2026-12-12T10:00:00",
                "ends_at": "2026-12-12T07:45:00",
            },
            headers=headers,
        )
        assert invalid_slot.status_code == 422

    assert els_client.calls == [
        "machines",
        "machines",
        "balance",
        "my_page",
        "my_page",
        "calendar",
        "available_machines",
    ]


def test_development_requests_use_els_session_without_bearer(monkeypatch) -> None:
    monkeypatch.setenv("ELS_BOKA_ENVIRONMENT", "development")
    els_client = FakeELSClient()
    service = ELSService(client_factory=lambda: els_client)
    app = create_app(els_service=service)

    with TestClient(app) as client:
        response = client.get("/api/v1/machines")
        logout = client.delete("/api/v1/auth/session")
        response_after_logout = client.get("/api/v1/machines")

    assert response.status_code == 200
    assert response.json()[0]["name"] == "Vask 1"
    assert logout.status_code == 204
    assert response_after_logout.status_code == 200
    assert els_client.calls == ["machines", "machines"]
