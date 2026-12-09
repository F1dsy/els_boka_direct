from pathlib import Path
from urllib.parse import parse_qs

import httpx
from fastapi.testclient import TestClient

from els_boka_direct.client.els_client import ELSClient
from els_boka_direct.main import create_app
from els_boka_direct.services.authentication import AuthenticationService

WORKSPACE = Path(__file__).resolve().parents[1]


def _read_sample(name: str) -> str:
    return (WORKSPACE / name).read_text(encoding="utf-8")


def _transport(*, accept_login: bool) -> httpx.MockTransport:
    login_html = _read_sample("samples/login.html")
    response_html = (
        _read_sample("samples/sample.html") if accept_login else login_html
    )

    def handle(request: httpx.Request) -> httpx.Response:
        if request.method == "GET":
            assert request.url.path == "/DB0085/Default.aspx"
            return httpx.Response(
                200,
                text=login_html,
                headers={"set-cookie": "els_session=test-session; Path=/"},
                request=request,
            )

        assert request.method == "POST"
        assert request.url.path == "/DB0085/Default.aspx"
        assert request.headers.get("cookie") == "els_session=test-session"
        fields = parse_qs(request.content.decode("utf-8"))
        assert fields["ctl00$ContentPlaceHolder1$tbUsername"] == ["test-user"]
        assert fields["ctl00$ContentPlaceHolder1$tbPassword"] == ["test-password"]
        assert fields["__EVENTTARGET"] == ["ctl00$ContentPlaceHolder1$btOK"]
        assert fields["__VIEWSTATE"]
        assert fields["__EVENTVALIDATION"]
        return httpx.Response(200, text=response_html, request=request)

    return httpx.MockTransport(handle)


def test_login_api_creates_session_and_logout_closes_it() -> None:
    auth_service = AuthenticationService(
        client_factory=lambda: ELSClient(
            base_url="https://test.local",
            transport=_transport(accept_login=True),
        )
    )
    app = create_app(authentication_service=auth_service)

    with TestClient(app) as client:
        response = client.post(
            "/api/v1/auth/login",
            json={"username": "test-user", "password": "test-password"},
        )

        assert response.status_code == 200
        data = response.json()
        assert data["token_type"] == "bearer"
        assert data["expires_in"] == 1800
        assert data["access_token"]
        assert "test-password" not in response.text

        logout = client.delete(
            "/api/v1/auth/session",
            headers={"Authorization": f"Bearer {data['access_token']}"},
        )
        assert logout.status_code == 204


def test_login_api_rejects_credentials_when_login_form_remains() -> None:
    auth_service = AuthenticationService(
        client_factory=lambda: ELSClient(
            base_url="https://test.local",
            transport=_transport(accept_login=False),
        )
    )
    app = create_app(authentication_service=auth_service)

    with TestClient(app) as client:
        response = client.post(
            "/api/v1/auth/login",
            json={"username": "test-user", "password": "test-password"},
        )

    assert response.status_code == 401
    assert "test-password" not in response.text
