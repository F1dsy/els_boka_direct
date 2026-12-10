"""Application configuration loaded from environment variables."""

import os
from dataclasses import dataclass

from dotenv import find_dotenv, load_dotenv


@dataclass(frozen=True, slots=True)
class Settings:
    els_boka_base_url: str
    els_boka_username: str
    els_boka_password: str


def get_settings() -> Settings:
    load_dotenv(find_dotenv(usecwd=True))
    return Settings(
        els_boka_base_url=os.environ.get(
            "ELS_BOKA_BASE_URL", "https://web.vasketur.dk"
        ).rstrip("/"),
        els_boka_username=os.environ.get("ELS_BOKA_USERNAME", ""),
        els_boka_password=os.environ.get("ELS_BOKA_PASSWORD", ""),
    )
