"""Helpers for reading and submitting ASP.NET Web Forms pages."""

from collections.abc import Mapping
from dataclasses import dataclass
from html import unescape
import re

from bs4 import BeautifulSoup
from bs4.element import Tag

FormFields = tuple[tuple[str, str], ...]

_POSTBACK_PATTERN = re.compile(
    r"""__doPostBack\s*\(\s*(['"])(.*?)\1\s*,\s*(['"])(.*?)\3\s*\)""",
    re.DOTALL,
)


class WebFormsParseError(ValueError):
    """Raised when a Web Forms form or postback cannot be parsed."""


@dataclass(frozen=True, slots=True)
class WebFormsPostback:
    action: str
    method: str
    fields: FormFields


@dataclass(frozen=True, slots=True)
class WebFormsForm:
    """This class represents a parsed form and includes the action and method
    as well as all relevant FormFields with their names and values."""

    action: str
    method: str
    fields: FormFields

    def prepare_postback(
        self,
        event_target: str,
        event_argument: str = "",
        values: Mapping[str, str] | None = None,
    ) -> WebFormsPostback:
        """Return form fields updated for the requested ASP.NET postback."""
        if not event_target:
            raise ValueError("event_target must not be empty")

        replacements = dict(values or {})
        fields: list[tuple[str, str]] = []
        found: set[str] = set()
        for name, value in self.fields:
            if name in {"__EVENTTARGET", "__EVENTARGUMENT"}:
                continue
            if name in replacements:
                fields.append((name, replacements[name]))
                found.add(name)
            else:
                fields.append((name, value))

        missing = replacements.keys() - found
        if missing:
            raise WebFormsParseError(
                f"Form fields were not found: {', '.join(sorted(missing))}"
            )

        fields.extend(
            (
                ("__EVENTTARGET", event_target),
                ("__EVENTARGUMENT", event_argument),
            )
        )
        return WebFormsPostback(
            action=self.action,
            method=self.method,
            fields=tuple(fields),
        )

    def prepare_postback_from_link(self, href: str) -> WebFormsPostback:
        """Prepare a postback from an ASP.NET ``__doPostBack`` link."""
        target, argument = parse_postback_link(href)
        return self.prepare_postback(target, argument)


def _is_disabled(element: Tag) -> bool:
    return element.has_attr("disabled")


def _successful_fields(form: Tag) -> FormFields:
    fields: list[tuple[str, str]] = []
    for control in form.find_all(["input", "select", "textarea"]):
        if not isinstance(control, Tag) or _is_disabled(control):
            continue

        name = control.get("name")
        if not isinstance(name, str) or not name:
            continue

        control_type = str(control.get("type", "text")).casefold()
        if control.name == "input":
            if control_type in {"button", "submit", "reset", "image", "file"}:
                continue
            if control_type in {"checkbox", "radio"} and not control.has_attr(
                "checked"
            ):
                continue
            value = str(
                control.get("value", "on" if control_type == "checkbox" else "")
            )
            fields.append((name, value))
        elif control.name == "textarea":
            fields.append((name, control.get_text()))
        else:
            options = control.find_all("option")
            selected = [
                option
                for option in options
                if option.has_attr("selected") and not _is_disabled(option)
            ]
            if not selected and not control.has_attr("multiple"):
                selected = [option for option in options if not _is_disabled(option)][
                    :1
                ]

            for option in selected:
                option_value = option.get("value")
                value = (
                    str(option_value)
                    if option_value is not None
                    else option.get_text(strip=True)
                )
                fields.append((name, value))

    return tuple(fields)


def parse_webforms_form(html: str, form_id: str = "form1") -> WebFormsForm:
    """Extract the action, method, and successful controls from a Web Forms page."""
    soup = BeautifulSoup(html, "html.parser")
    form = soup.find("form", id=form_id)
    if not isinstance(form, Tag):
        raise WebFormsParseError(f"Form with id {form_id!r} was not found")

    action = form.get("action", "")
    method = str(form.get("method", "get")).casefold()
    return WebFormsForm(
        action=str(action),
        method=method,
        fields=_successful_fields(form),
    )


def parse_postback_link(href: str) -> tuple[str, str]:
    """Extract the event target and argument from a ``__doPostBack`` link."""
    match = _POSTBACK_PATTERN.search(unescape(href))
    if match is None:
        raise WebFormsParseError("Link does not contain a __doPostBack call")
    return match.group(2), match.group(4)
