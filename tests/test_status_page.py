from pathlib import Path

import pytest

from els_boka_direct.models.machine import Machine, MachineType
from els_boka_direct.scraper.status_page import (
    StatusPageParseError,
    parse_status_page,
)


def test_parse_sample_status_page() -> None:
    sample_path = Path(__file__).resolve().parents[1] / "samples" / "sample.html"

    machines = parse_status_page(sample_path.read_text(encoding="utf-8"))

    assert machines == [
        Machine(
            name="Vask 1",
            machine_type=MachineType.WASHER,
            state_label="Optaget, startet",
            status_text="Vask 1 Klar ca: 17:59",
            booked_by_me=False,
        ),
        Machine(
            name="Vask 2",
            machine_type=MachineType.WASHER,
            state_label="Ledig",
            status_text="Vask 2 Afsluttedes 17:42",
            booked_by_me=False,
        ),
        Machine(
            name="Vask 3",
            machine_type=MachineType.WASHER,
            state_label="Ledig",
            status_text="Vask 3 Afsluttedes 17:15",
            booked_by_me=False,
        ),
        Machine(
            name="Tør 4",
            machine_type=MachineType.DRYER,
            state_label="Optaget, startet",
            status_text="Tør 4 Klar ca: 18:23",
            booked_by_me=False,
        ),
    ]


def test_parse_status_page_rejects_non_status_html() -> None:
    with pytest.raises(StatusPageParseError, match="No machine groups found"):
        parse_status_page("<html><body>Sign in</body></html>")
