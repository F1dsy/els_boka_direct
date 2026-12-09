"""BeautifulSoup parser for the ELS Booking page."""

import re

from bs4 import BeautifulSoup
from bs4.element import Tag

from els_boka_direct.models.machine import Machine, MachineType


class BookingPageParseError(ValueError):
    """Raised when the response is not a recognizable Booking page."""


def parse_booking_page(html: str) -> list:
    """Extract individual washers and dryers from an ELS Booking page response."""
    soup = BeautifulSoup(html, "html.parser")

    return []
