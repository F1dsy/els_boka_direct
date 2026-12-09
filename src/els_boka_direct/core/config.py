"""Application configuration loaded from environment variables."""

import os
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Settings:
    els_boka_base_url: str


def get_settings() -> Settings:
    return Settings(
        els_boka_base_url=os.environ.get(
            "ELS_BOKA_BASE_URL", "https://web.vasketur.dk"
        ).rstrip("/")
    )
