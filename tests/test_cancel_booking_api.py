from fastapi.testclient import TestClient

from els_boka_direct.client.els_client import ELSClient
from els_boka_direct.main import create_app
from els_boka_direct.scraper.login_page import LoginPageResult
from els_boka_direct.services.service import ELSService


class FakeELSClient(ELSClient):
    def __init__(self) -> None:
        self.cancelled_ids: list[str] = []

    async def login(self, _username: str, _password: str) -> LoginPageResult:
        return LoginPageResult(authenticated=True)

    async def cancel_booking(self, booking_id: str) -> bool:
        self.cancelled_ids.append(booking_id)
        return booking_id == "id:Vask 3:2026-12-12:10"

    async def aclose(self) -> None:
        pass


def test_cancel_booking_endpoint_requires_auth_and_reports_result() -> None:
    els_client = FakeELSClient()
    service = ELSService(client_factory=lambda: els_client)
    app = create_app(authentication_service=service)

    with TestClient(app) as client:
        assert (
            client.delete("/api/v1/bookings/id:Vask%203:2026-12-12:10").status_code
            == 401
        )

        login = client.post(
            "/api/v1/auth/login",
            json={"username": "user", "password": "password"},
        )
        headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

        cancelled = client.delete(
            "/api/v1/bookings/id:Vask%203:2026-12-12:10",
            headers=headers,
        )
        missing = client.delete(
            "/api/v1/bookings/missing",
            headers=headers,
        )

    assert cancelled.status_code == 204
    assert missing.status_code == 404
    assert els_client.cancelled_ids == [
        "id:Vask 3:2026-12-12:10",
        "missing",
    ]
