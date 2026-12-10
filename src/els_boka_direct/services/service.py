"""workflow and in-memory authenticated ELS sessions."""

import asyncio
from dataclasses import dataclass
from datetime import datetime, date
import secrets
from time import monotonic
from typing import Callable

from els_boka_direct.api.schemas import BalanceAndTransactions, Booking as APIBooking
from els_boka_direct.api.schemas import CalendarSlot as APICalendarSlot

from els_boka_direct.client.els_client import ELSClient
from els_boka_direct.models.balance import Balance
from els_boka_direct.models.machine import Machine

SESSION_TTL_SECONDS = 30 * 60


class InvalidCredentialsError(ValueError):
    """Raised when ELS rejects the supplied credentials."""


class SessionNotFoundError(LookupError):
    """Raised when an API session is missing or has expired."""


class MachineNotFoundError(LookupError):
    """Raised when a machine is not present on the status page."""


@dataclass(frozen=True, slots=True)
class LoginSession:
    access_token: str
    expires_in: int


@dataclass(slots=True)
class _StoredSession:
    client: ELSClient
    last_used: float


class ELSService:
    """Create and manage per-client ELS sessions in this process."""

    def __init__(
        self,
        client_factory: Callable[[], ELSClient] = ELSClient,
        session_ttl_seconds: int = SESSION_TTL_SECONDS,
    ) -> None:
        if session_ttl_seconds <= 0:
            raise ValueError("session_ttl_seconds must be positive")
        self._client_factory = client_factory
        self._session_ttl_seconds = session_ttl_seconds
        self._sessions: dict[str, _StoredSession] = {}
        self._lock = asyncio.Lock()

    async def login(self) -> LoginSession:
        await self._purge_expired()
        client = self._client_factory()
        retained = False
        try:
            result = await client.login()
            if not result.authenticated:
                raise InvalidCredentialsError(
                    result.message or "Invalid username or password"
                )

            access_token = secrets.token_urlsafe(32)
            async with self._lock:
                self._sessions[access_token] = _StoredSession(
                    client=client,
                    last_used=monotonic(),
                )
            retained = True
            return LoginSession(
                access_token=access_token,
                expires_in=self._session_ttl_seconds,
            )
        finally:
            if not retained:
                await client.aclose()

    async def get_client(self, access_token: str) -> ELSClient:
        await self._purge_expired()
        async with self._lock:
            session = self._sessions.get(access_token)
            if session is None:
                raise SessionNotFoundError("API session is invalid or expired")
            session.last_used = monotonic()
            return session.client

    async def logout(self, access_token: str) -> bool:
        await self._purge_expired()
        async with self._lock:
            session = self._sessions.pop(access_token, None)
        if session is None:
            return False
        await session.client.aclose()
        return True

    async def close(self) -> None:
        async with self._lock:
            sessions = list(self._sessions.values())
            self._sessions.clear()
        for session in sessions:
            await session.client.aclose()

    async def _purge_expired(self) -> None:
        now = monotonic()
        async with self._lock:
            expired_tokens = [
                token
                for token, session in self._sessions.items()
                if now - session.last_used >= self._session_ttl_seconds
            ]
            expired = [self._sessions.pop(token) for token in expired_tokens]
        for session in expired:
            await session.client.aclose()

    async def get_status(self, access_token: str) -> list[Machine]:
        client = await self.get_client(access_token)
        return await client.get_machines()

    async def get_machine(self, access_token: str, machine_name: str) -> Machine:
        machines = await self.get_status(access_token)
        for machine in machines:
            if machine.name.casefold() == machine_name.casefold():
                return machine
        raise MachineNotFoundError(f"Machine {machine_name!r} was not found")

    async def get_balance(self, access_token: str) -> BalanceAndTransactions:
        client = await self.get_client(access_token)
        balance = await client.get_balance()

        return BalanceAndTransactions(
            current_balance=balance.current_balance, transactions=balance.transactions
        )

    async def get_bookings(self, access_token: str) -> list[APIBooking]:
        client = await self.get_client(access_token)
        bookings = await client.get_my_page()

        api_bookings = []
        for booking in bookings:
            api_bookings.append(
                APIBooking(
                    booking_id=booking.booking_id,
                    machine_name=booking.machine.name,
                    timeslot=booking.timeslot,
                    date=booking.date,
                )
            )

        return api_bookings

    async def get_booking(
        self, access_token: str, booking_id: str
    ) -> APIBooking | None:
        bookings = await self.get_bookings(access_token)
        for booking in bookings:
            if booking.booking_id == booking_id:
                return booking
        return None

    async def cancel_booking(self, access_token: str, booking_id: str) -> bool:
        client = await self.get_client(access_token)
        return await client.cancel_booking(booking_id)

    async def get_calendar_slots(
        self,
        access_token: str,
        start_date: date,
        end_date: date,
    ) -> list[APICalendarSlot]:
        client = await self.get_client(access_token)
        return await client.get_calendar_slots(start_date, end_date)

    async def get_available_machines(
        self,
        access_token: str,
        slot: APICalendarSlot,
    ) -> list[Machine]:
        if not slot.available:
            return []

        client = await self.get_client(access_token)
        return await client.get_available_machines(slot)
