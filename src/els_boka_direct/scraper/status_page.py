"""BeautifulSoup parser for the ELS machine status page."""

import re

from bs4 import BeautifulSoup
from bs4.element import Tag

from els_boka_direct.models.machine import Machine, MachineType


class StatusPageParseError(ValueError):
    """Raised when the response is not a recognizable machine status page."""


def _text(element: Tag | None) -> str | None:
    if element is None:
        return None
    value = element.get_text(" ", strip=True)
    return value or None


def _parse_booked_by_me(card: Tag) -> bool | None:
    field = card.select_one('input[name$="$BookedByMe"]')
    if field is None:
        return None

    value = str(field.get("value", "")).strip().casefold()
    if value in {"true", "1"}:
        return True
    if value in {"false", "0"}:
        return False
    raise StatusPageParseError("Unrecognized BookedByMe value")


def _machine_type(title: str) -> MachineType:
    machine_types = {
        "Vaskemaskine": MachineType.WASHER,
        "Tørretumbler": MachineType.DRYER,
    }
    try:
        return machine_types[title]
    except KeyError as error:
        raise StatusPageParseError(
            f"Unrecognized machine type: {title}"
        ) from error


def parse_status_page(html: str) -> list[Machine]:
    """Extract individual washers and dryers from an ELS status page response."""
    soup = BeautifulSoup(html, "html.parser")
    grids = soup.select(".machine-group-grid")
    if not grids:
        raise StatusPageParseError(
            "No machine groups found; response may not be the status page"
        )

    machines: list[Machine] = []
    for grid in grids:
        equipment_icon = grid.find_previous("img", title=True)
        equipment_type = (
            str(equipment_icon.get("title", "")).strip()
            if isinstance(equipment_icon, Tag)
            else ""
        )
        if not equipment_type:
            raise StatusPageParseError("Machine list is missing its equipment type")
        machine_type = _machine_type(equipment_type)

        cards = grid.select(".machine-group-card")
        if not cards:
            raise StatusPageParseError("Machine list contains no machine cards")

        for card in cards:
            title = _text(card.select_one(".info-row span[id='MaskGrpTitle']"))
            if title is None:
                raise StatusPageParseError("Machine card is missing its title")
            match = re.fullmatch(r"(.+?)(?:\s*\((.*)\))?", title)
            if match is None:
                raise StatusPageParseError(f"Unrecognized machine title: {title}")

            machines.append(
                Machine(
                    name=match.group(1).strip(),
                    machine_type=machine_type,
                    state_label=match.group(2),
                    status_text=_text(
                        card.select_one(".machine-group-status span[id='LabelStatus']")
                    ),
                    booked_by_me=_parse_booked_by_me(card),
                )
            )

    return machines
