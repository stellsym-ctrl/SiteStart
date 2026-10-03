"""Reads keys and the dashboard sign-in settings from environment variables.

Every variable is listed, without values, in .env.example. Locally they come from .env; on Render,
from the service's Environment tab. Real environment variables win over .env.
"""

import os
from collections.abc import Mapping
from dataclasses import dataclass, fields
from functools import cache

from dotenv import load_dotenv


class MissingSetting(RuntimeError):
    """An environment variable the program needs is not set."""


@dataclass(frozen=True)
class Config:
    # Stage A: pipeline
    database_url: str | None = None
    anthropic_api_key: str | None = None
    datasf_app_token: str | None = None
    # Stage B: dashboard, sending, customer sync
    owner_email: str | None = None  # the only account that can sign in (ADR-030)
    google_client_id: str | None = None
    google_client_secret: str | None = None
    session_secret: str | None = None
    postmark_server_token: str | None = None
    email_from_address: str | None = None
    reply_to_address: str | None = None
    stripe_api_key: str | None = None
    tally_api_key: str | None = None
    tally_form_id: str | None = None
    # Stage C: reply inbox
    gmail_client_id: str | None = None
    gmail_client_secret: str | None = None
    gmail_refresh_token: str | None = None

    @classmethod
    def from_env(cls, environ: Mapping[str, str]) -> "Config":
        """Each field reads the variable of the same name in capitals. Empty counts as unset."""
        return cls(**{f.name: environ.get(f.name.upper()) or None for f in fields(cls)})

    def require(self, name: str) -> str:
        """The value of a setting, or a clear error naming the variable to set."""
        value = getattr(self, name)
        if not value:
            raise MissingSetting(
                f"{name.upper()} is not set. Add it to .env locally, "
                "or to the service's Environment tab on Render."
            )
        return value


@cache
def get_config() -> Config:
    load_dotenv(override=False)
    return Config.from_env(os.environ)
