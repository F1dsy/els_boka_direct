"""Public API routes."""

from datetime import datetime
from collections.abc import Awaitable
from typing import Any, NoReturn, TypeVar

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from els_boka_direct.api.schemas import (
    AvailableSlot,
    Booking,
    BookingRequest,
    LoginRequest,
    LoginResponse,
    SettingsUpdate,
)
from els_boka_direct.client.els_client import ELSClientError
from els_boka_direct.client.webforms import WebFormsParseError
from els_boka_direct.models.balance import Balance
from els_boka_direct.models.machine import Machine
from els_boka_direct.scraper.balance_page import BalancePageParseError
from els_boka_direct.scraper.booking_page import BookingPageParseError
from els_boka_direct.scraper.login_page import LoginPageParseError
from els_boka_direct.scraper.my_page_page import MyPagePageParseError
from els_boka_direct.scraper.status_page import StatusPageParseError
from els_boka_direct.services.service import (
    ELSService,
    InvalidCredentialsError,
    MachineNotFoundError,
    SessionNotFoundError,
)

router = APIRouter()
v1_router = APIRouter(prefix="/api/v1")
bearer_scheme = HTTPBearer(auto_error=False)


def get_els_service(request: Request) -> ELSService:
    return request.app.state.authentication_service


def get_access_token(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> str:
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Bearer session token required",
        )
    return credentials.credentials


_Result = TypeVar("_Result")


async def _call_service(operation: Awaitable[_Result]) -> _Result:
    try:
        return await operation
    except SessionNotFoundError as error:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(error),
        ) from error
    except (
        ELSClientError,
        WebFormsParseError,
        BalancePageParseError,
        BookingPageParseError,
        LoginPageParseError,
        MyPagePageParseError,
        StatusPageParseError,
    ) as error:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Could not retrieve data from ELS Boka Direkt",
        ) from error


def _not_implemented(feature: str) -> NoReturn:
    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail=f"{feature} is not implemented yet",
    )


@v1_router.post("/auth/login", response_model=LoginResponse, tags=["authentication"])
async def authenticate_els(
    credentials: LoginRequest,
    auth_service: ELSService = Depends(get_els_service),
) -> LoginResponse:
    """Log in to ELS and create an in-memory API session."""
    try:
        session = await auth_service.login(
            credentials.username,
            credentials.password.get_secret_value(),
        )
    except InvalidCredentialsError as error:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(error),
        ) from error
    except (ELSClientError, WebFormsParseError, LoginPageParseError) as error:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Could not complete login with ELS Boka Direkt",
        ) from error

    return LoginResponse(
        access_token=session.access_token,
        expires_in=session.expires_in,
    )


@v1_router.delete(
    "/auth/session",
    status_code=status.HTTP_204_NO_CONTENT,
    tags=["authentication"],
)
async def logout(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    auth_service: ELSService = Depends(get_els_service),
) -> Response:
    """End an in-memory API session."""
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Bearer session token required",
        )
    if not await auth_service.logout(credentials.credentials):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="API session is invalid or expired",
        )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/health", tags=["health"])
async def health() -> dict[str, str]:
    return {"status": "ok"}


@v1_router.get("/machines", response_model=list[Machine], tags=["machines"])
async def list_machines(
    access_token: str = Depends(get_access_token),
    service: ELSService = Depends(get_els_service),
) -> list[Machine]:
    """List washers and dryers with their latest status."""
    return await _call_service(service.get_status(access_token))


@v1_router.get(
    "/machines/{machine_name}",
    response_model=Machine,
    tags=["machines"],
)
async def get_machine(
    machine_name: str,
    access_token: str = Depends(get_access_token),
    service: ELSService = Depends(get_els_service),
) -> Machine:
    """Get the latest status of one machine by its displayed name."""
    try:
        return await _call_service(service.get_machine(access_token, machine_name))
    except MachineNotFoundError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(error),
        ) from error


@v1_router.get(
    "/machines/{machine_name}/availability",
    response_model=list[AvailableSlot],
    tags=["bookings"],
)
async def get_machine_availability(
    machine_name: str,
    start: datetime = Query(description="Start of the requested availability range"),
    end: datetime = Query(description="End of the requested availability range"),
    access_token: str = Depends(get_access_token),
    service: ELSService = Depends(get_els_service),
) -> list[AvailableSlot]:
    """List bookable time slots for a machine in a time range."""
    if end <= start:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="end must be later than start",
        )
    try:
        return await _call_service(
            service.get_availability(access_token, machine_name, start, end)
        )
    except MachineNotFoundError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(error),
        ) from error


@v1_router.get("/balance", response_model=Balance, tags=["account"])
async def get_balance(
    access_token: str = Depends(get_access_token),
    service: ELSService = Depends(get_els_service),
) -> Balance:
    """Get the current balance and visible transaction history."""
    return await _call_service(service.get_balance(access_token))


@v1_router.get("/bookings", response_model=list[Booking], tags=["bookings"])
async def list_bookings(
    access_token: str = Depends(get_access_token),
    service: ELSService = Depends(get_els_service),
) -> list[Booking]:
    """List the current user's bookings."""
    return await _call_service(service.get_bookings(access_token))


@v1_router.post(
    "/bookings",
    response_model=Booking,
    status_code=status.HTTP_201_CREATED,
    tags=["bookings"],
)
async def create_booking(booking: BookingRequest) -> Booking:
    """Book a machine for a requested time range."""
    _not_implemented("Booking creation")


@v1_router.get(
    "/bookings/{booking_id}",
    response_model=Booking,
    tags=["bookings"],
)
async def get_booking(
    booking_id: str,
    access_token: str = Depends(get_access_token),
    service: ELSService = Depends(get_els_service),
) -> Booking:
    """Get one of the current user's bookings."""
    booking = await _call_service(service.get_booking(access_token, booking_id))
    if booking is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Booking was not found",
        )
    return booking


@v1_router.delete(
    "/bookings/{booking_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    tags=["bookings"],
)
async def cancel_booking(booking_id: str) -> None:
    """Cancel one of the current user's bookings."""
    _not_implemented("Booking cancellation")


@v1_router.get("/account", response_model=dict[str, Any], tags=["account"])
async def get_account() -> dict[str, Any]:
    """Get the current user's account details."""
    _not_implemented("Account retrieval")


@v1_router.get("/settings", response_model=dict[str, Any], tags=["settings"])
async def get_settings() -> dict[str, Any]:
    """Get the current user's settings."""
    _not_implemented("Settings retrieval")


@v1_router.patch("/settings", tags=["settings"])
async def update_settings(settings_update: SettingsUpdate) -> dict[str, Any]:
    """Update supported user settings."""
    _not_implemented("Settings updates")
