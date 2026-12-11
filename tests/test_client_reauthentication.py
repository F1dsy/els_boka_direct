import asyncio
from pathlib import Path

import httpx
import pytest

from els_boka_direct.client.els_client import ELSClient, ELSClientError


WORKSPACE = Path(__file__).resolve().parents[1]
LOGIN_PAGE = (WORKSPACE / "samples" / "login.html").read_text(encoding="utf-8")
MACHINES_PAGE = (WORKSPACE / "samples" / "sample.html").read_text(encoding="utf-8")
ERROR_INFO_PAGE_PATH = "/DB0085/ErrorPages/ErrorInfoPage.aspx"
LOGGED_OUT_PAGE = """
<html>
  <span id="lblErrorMsg">An unknown error occurred.</span>
  <a id="lnkStartpage" href="../Default.aspx">Gå till startsidan</a>
</html>
"""


@pytest.mark.parametrize("redirect_to_error_page", [False, True])
def test_get_machines_reauthenticates_and_retries_the_requested_page(
    redirect_to_error_page: bool,
) -> None:
    requests: list[httpx.Request] = []

    def handle_request(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if request.url.path == "/DB0085/Machine/MachineGroupStat.aspx":
            if request.headers.get("cookie") == "els_session=restored":
                return httpx.Response(200, text=MACHINES_PAGE, request=request)
            if redirect_to_error_page:
                return httpx.Response(
                    302,
                    headers={"location": ERROR_INFO_PAGE_PATH},
                    request=request,
                )
            return httpx.Response(200, text=LOGIN_PAGE, request=request)

        if request.url.path == ERROR_INFO_PAGE_PATH:
            return httpx.Response(
                200,
                text=LOGGED_OUT_PAGE,
                request=request,
            )

        if request.url.path == "/DB0085/Default.aspx":
            if request.method == "GET":
                return httpx.Response(
                    200,
                    text=LOGIN_PAGE,
                    headers={"set-cookie": "els_session=restored; Path=/"},
                    request=request,
                )
            return httpx.Response(200, text=MACHINES_PAGE, request=request)

        raise AssertionError(f"Unexpected request: {request.method} {request.url}")

    async def run():
        client = ELSClient(
            base_url="https://els.test",
            els_username="test-user",
            els_password="test-password",
            transport=httpx.MockTransport(handle_request),
        )
        try:
            return await client.get_machines()
        finally:
            await client.aclose()

    machines = asyncio.run(run())

    expected_paths = ["/DB0085/Machine/MachineGroupStat.aspx"]
    if redirect_to_error_page:
        expected_paths.append(ERROR_INFO_PAGE_PATH)
    expected_paths.extend(
        [
            "/DB0085/Default.aspx",
            "/DB0085/Default.aspx",
            "/DB0085/Machine/MachineGroupStat.aspx",
        ]
    )
    assert [request.url.path for request in requests] == expected_paths
    assert [machine.name for machine in machines] == [
        "Vask 1",
        "Vask 2",
        "Vask 3",
        "Tør 4",
    ]


def test_failed_reauthentication_saves_response_to_log_html(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.chdir(tmp_path)
    requests: list[httpx.Request] = []

    def handle_request(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if request.url.path == "/DB0085/Machine/MachineGroupStat.aspx":
            return httpx.Response(200, text=LOGIN_PAGE, request=request)
        if request.url.path == "/DB0085/Default.aspx":
            if request.method == "GET":
                return httpx.Response(
                    200,
                    text=LOGIN_PAGE,
                    headers={"set-cookie": "els_session=restored; Path=/"},
                    request=request,
                )
            return httpx.Response(200, text=MACHINES_PAGE, request=request)
        raise AssertionError(f"Unexpected request: {request.method} {request.url}")

    async def run() -> None:
        client = ELSClient(
            base_url="https://els.test",
            els_username="test-user",
            els_password="test-password",
            transport=httpx.MockTransport(handle_request),
        )
        try:
            await client.get_machines()
        finally:
            await client.aclose()

    with pytest.raises(ELSClientError, match="session could not be restored"):
        asyncio.run(run())

    assert (tmp_path / "log.html").read_text(encoding="utf-8") == LOGIN_PAGE


def test_logged_out_page_body_triggers_reauthentication() -> None:
    requests: list[httpx.Request] = []

    def handle_request(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if request.url.path == "/DB0085/Machine/MachineGroupStat.aspx":
            if request.headers.get("cookie") == "els_session=restored":
                return httpx.Response(200, text=MACHINES_PAGE, request=request)
            return httpx.Response(200, text=LOGGED_OUT_PAGE, request=request)

        if request.url.path == "/DB0085/Default.aspx":
            if request.method == "GET":
                return httpx.Response(
                    200,
                    text=LOGIN_PAGE,
                    headers={"set-cookie": "els_session=restored; Path=/"},
                    request=request,
                )
            return httpx.Response(200, text=MACHINES_PAGE, request=request)

        raise AssertionError(f"Unexpected request: {request.method} {request.url}")

    async def run():
        client = ELSClient(
            base_url="https://els.test",
            els_username="test-user",
            els_password="test-password",
            transport=httpx.MockTransport(handle_request),
        )
        try:
            return await client.get_machines()
        finally:
            await client.aclose()

    machines = asyncio.run(run())

    assert [request.url.path for request in requests] == [
        "/DB0085/Machine/MachineGroupStat.aspx",
        "/DB0085/Default.aspx",
        "/DB0085/Default.aspx",
        "/DB0085/Machine/MachineGroupStat.aspx",
    ]
    assert [machine.name for machine in machines] == [
        "Vask 1",
        "Vask 2",
        "Vask 3",
        "Tør 4",
    ]
