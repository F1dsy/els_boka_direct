"""Request and response schemas for the public API."""

from datetime import datetime, time, date
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, Field, SecretStr, model_validator

from els_boka_direct.models.balance import BalanceTransaction


class BookingRequest(BaseModel):
    machine_name: str = Field(min_length=1)
    starts_at: datetime
    ends_at: datetime

    @model_validator(mode="after")
    def validate_time_range(self) -> "BookingRequest":
        if self.ends_at <= self.starts_at:
            raise ValueError("ends_at must be later than starts_at")
        return self


class Booking(BaseModel):
    booking_id: str
    machine_name: str
    timeslot: tuple[time, time]
    date: date


class CalendarSlot(BaseModel):
    starts_at: datetime
    ends_at: datetime
    available: bool


class BalanceAndTransactions(BaseModel):
    current_balance: Decimal
    transactions: tuple[BalanceTransaction, ...]


SettingsUpdate = dict[str, Any]


class LoginRequest(BaseModel):
    username: str = Field(min_length=1)
    password: SecretStr = Field(min_length=1)


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
