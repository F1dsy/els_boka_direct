"""BeautifulSoup parser for the ELS balance page."""

from datetime import date, time
from decimal import Decimal, InvalidOperation

from bs4 import BeautifulSoup
from bs4.element import Tag

from els_boka_direct.models.balance import Balance, BalanceTransaction


class BalancePageParseError(ValueError):
    """Raised when the response is not a recognizable balance page."""


def _text(element: Tag | None) -> str | None:
    if element is None:
        return None
    value = element.get_text(" ", strip=True)
    return value or None


def _parse_amount(value: str) -> Decimal:
    normalized = value.strip().replace(".", "").replace(",", ".")
    try:
        return Decimal(normalized)
    except InvalidOperation as error:
        raise BalancePageParseError(f"Invalid balance amount: {value}") from error


def _parse_current_balance(soup: BeautifulSoup) -> Decimal:
    text = _text(soup.select_one("#lbCurrentBalance"))
    if text is None:
        raise BalancePageParseError("Current balance is missing")

    value = text.partition(":")[2].strip() if ":" in text else text
    return _parse_amount(value)


def _parse_transactions(soup: BeautifulSoup) -> tuple[BalanceTransaction, ...]:
    table = soup.select_one("#pnLoadBalance table")
    if table is None:
        raise BalancePageParseError("Transaction table is missing")

    transactions: list[BalanceTransaction] = []
    for row in table.select("tr"):
        if row.find("th") or row.select_one("td b"):
            continue
        cells = row.find_all("td", recursive=False)
        if not cells:
            continue
        if len(cells) != 4:
            raise BalancePageParseError(
                "Transaction row must contain date, time, object, and amount"
            )

        date_text, time_text, object_name, amount_text = (
            cell.get_text(" ", strip=True) for cell in cells
        )
        try:
            transaction_date = date.fromisoformat(date_text)
            transaction_time = time.fromisoformat(time_text)
        except ValueError as error:
            raise BalancePageParseError(
                f"Invalid transaction date or time: {date_text} {time_text}"
            ) from error
        if not object_name:
            raise BalancePageParseError("Transaction object is missing")

        transactions.append(
            BalanceTransaction(
                date=transaction_date,
                time=transaction_time,
                machine_name=object_name,
                amount=_parse_amount(amount_text),
            )
        )

    return tuple(transactions)


def _has_page_link(soup: BeautifulSoup, link_id: str) -> bool:
    link = soup.find("a", id=link_id)
    return isinstance(link, Tag) and bool(link.get("href"))


def parse_balance_page(html: str) -> Balance:
    """Extract the current balance, visible transactions, and pagination."""
    soup = BeautifulSoup(html, "html.parser")
    if soup.select_one("#pnLoadBalance") is None:
        raise BalancePageParseError(
            "Balance content not found; response may not be the balance page"
        )

    return Balance(
        current_balance=_parse_current_balance(soup),
        transactions=_parse_transactions(soup),
        has_previous_page=_has_page_link(soup, "hlPrevious"),
        has_next_page=_has_page_link(soup, "hlNext"),
    )
