"""BeautifulSoup parser for the ELS My Page page."""

import re

from bs4 import BeautifulSoup
from bs4.element import Tag

from els_boka_direct.models.machine import Machine, MachineType


class MyPagePageParseError(ValueError):
    """Raised when the response is not a recognizable My Page page."""


def parse_my_page_page(html: str) -> list:
    """Extract individual washers and dryers from an ELS My Page page response."""
    soup = BeautifulSoup(html, "html.parser")

    return []
