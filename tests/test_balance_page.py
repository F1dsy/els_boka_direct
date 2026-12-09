from datetime import date, time
from decimal import Decimal
from pathlib import Path

import pytest

from els_boka_direct.models.balance import Balance, BalanceTransaction
from els_boka_direct.scraper.balance_page import (
    BalancePageParseError,
    parse_balance_page,
)


def test_parse_sample_balance_page() -> None:
    sample_path = Path(__file__).resolve().parents[1] / "samples" / "saldo.html"

    balance = parse_balance_page(sample_path.read_text(encoding="utf-8"))

    assert balance == Balance(
        current_balance=Decimal("-35.25"),
        transactions=(
            BalanceTransaction(
                date=date(2026, 12, 4),
                time=time(13, 34, 7),
                object_name="Tør 4",
                amount=Decimal("9.25"),
            ),
            BalanceTransaction(
                date=date(2026, 12, 4),
                time=time(12, 28, 21),
                object_name="Vask 1",
                amount=Decimal("12.00"),
            ),
            BalanceTransaction(
                date=date(2026, 12, 4),
                time=time(12, 26, 44),
                object_name="Vask 3",
                amount=Decimal("14.00"),
            ),
            BalanceTransaction(
                date=date(2026, 11, 29),
                time=time(15, 37, 33),
                object_name="Tør 4",
                amount=Decimal("12.25"),
            ),
            BalanceTransaction(
                date=date(2026, 11, 29),
                time=time(14, 22, 18),
                object_name="Vask 1",
                amount=Decimal("14.00"),
            ),
        ),
        has_previous_page=False,
        has_next_page=True,
    )


def test_parse_balance_page_rejects_non_balance_html() -> None:
    with pytest.raises(BalancePageParseError, match="Balance content not found"):
        parse_balance_page("<html><body>Sign in</body></html>")
