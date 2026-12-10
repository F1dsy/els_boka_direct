"""Normalized account balance and transaction data."""

from dataclasses import dataclass
from datetime import date, time
from decimal import Decimal


@dataclass(frozen=True, slots=True)
class BalanceTransaction:
    date: date
    time: time
    machine_name: str
    amount: Decimal


@dataclass(frozen=True, slots=True)
class Balance:
    current_balance: Decimal
    transactions: tuple[BalanceTransaction, ...]
    has_previous_page: bool
    has_next_page: bool
