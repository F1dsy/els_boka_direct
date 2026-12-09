"""Parser for ELS Boka Direkt login responses."""

from dataclasses import dataclass

from bs4 import BeautifulSoup


class LoginPageParseError(ValueError):
    """Raised when a response cannot be recognized as login success or failure."""


@dataclass(frozen=True, slots=True)
class LoginPageResult:
    authenticated: bool
    message: str | None = None


def parse_login_page(html: str) -> LoginPageResult:
    """Determine login outcome from the returned ELS page."""
    soup = BeautifulSoup(html, "html.parser")
    if soup.find(id="LinkLogOut") is not None:
        return LoginPageResult(authenticated=True)

    username = soup.find(id="tbUsername")
    password = soup.find(id="tbPassword")
    if username is not None and password is not None:
        message_element = soup.find(id="MessageText")
        message = (
            message_element.get_text(" ", strip=True)
            if message_element is not None
            else ""
        )
        return LoginPageResult(
            authenticated=False,
            message=message or None,
        )

    raise LoginPageParseError(
        "Response did not contain recognizable login or authenticated-page markers"
    )