from datetime import date, time
from pathlib import Path

import pytest

from els_boka_direct.models.booking import Booking
from els_boka_direct.models.machine import Machine, MachineType
from els_boka_direct.scraper.my_page_page import (
    MyPagePageParseError,
    parse_my_page_page,
)


def test_parse_sample_my_page() -> None:
    sample_path = Path(__file__).resolve().parents[1] / "samples" / "my_page.html"

    bookings = parse_my_page_page(sample_path.read_text(encoding="utf-8"))

    assert bookings == [
        Booking(
            machine=Machine(
                name="Vask 3",
                machine_type=MachineType.WASHER,
                state_label=None,
                status_text=None,
                booked_by_me=True,
            ),
            date=date(2026, 12, 12),
            timeslot=(time(10, 0), time(12, 0)),
            cancel_button_name=(
                "ctl00$ContentPlaceHolder1$DataGridBookings$ctl02$ctl00"
            ),
            cancel_button_value="Afbestille",
        )
    ]


def test_parse_my_page_rejects_non_my_page_html() -> None:
    with pytest.raises(MyPagePageParseError, match="Bookings table is missing"):
        parse_my_page_page("<html><body>Sign in</body></html>")
