"""Application configuration loaded from environment variables."""

from __future__ import annotations

import os
from functools import lru_cache
from typing import Literal

from dotenv import load_dotenv
from pydantic import BaseModel, Field, SecretStr

load_dotenv()


def _parse_bool(value: str | None, default: bool = False) -> bool:
    """Parse common environment variable boolean strings safely."""
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


class Settings(BaseModel):
    """Runtime settings for GitHubMCP.

    Secrets are wrapped in ``SecretStr`` so tokens never leak in logs or reprs.
    """

    github_token: SecretStr | None = None
    allow_write: bool = False
    github_api_base_url: str = "https://api.github.com"
    request_timeout_seconds: float = Field(default=15.0, ge=1.0, le=60.0)
    max_retries: int = Field(default=2, ge=0, le=5)

    mcp_transport: Literal["stdio", "streamable-http"] = "stdio"
    host: str = "127.0.0.1"
    port: int = Field(default=8000, ge=1, le=65535)
    mcp_path: str = "/mcp"
    allowed_hosts: list[str] = Field(
        default_factory=lambda: ["127.0.0.1", "127.0.0.1:*", "localhost", "localhost:*"]
    )
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"

    @property
    def token_value(self) -> str | None:
        """Return the raw token string if non-empty, otherwise ``None``."""
        if self.github_token is None:
            return None
        raw = self.github_token.get_secret_value().strip()
        return raw or None

    @property
    def is_write_enabled(self) -> bool:
        """Return True only when write mode is explicitly enabled and a token exists."""
        return self.allow_write and self.token_value is not None


def load_settings() -> Settings:
    """Build a ``Settings`` instance from current environment variables."""
    raw_token = os.getenv("GITHUB_TOKEN", "").strip()
    token = SecretStr(raw_token) if raw_token else None

    transport_raw = os.getenv("MCP_TRANSPORT", "stdio").strip().lower()
    transport: Literal["stdio", "streamable-http"] = (
        "streamable-http" if transport_raw == "streamable-http" else "stdio"
    )

    log_level_raw = os.getenv("LOG_LEVEL", "INFO").strip().upper()
    valid_levels = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
    log_level = log_level_raw if log_level_raw in valid_levels else "INFO"

    allowed_hosts = ["127.0.0.1", "127.0.0.1:*", "localhost", "localhost:*"]
    render_hostname = os.getenv("RENDER_EXTERNAL_HOSTNAME", "").strip()
    if render_hostname:
        allowed_hosts.extend([render_hostname, f"{render_hostname}:*"])
    extra_hosts = os.getenv("ALLOWED_HOSTS", "").strip()
    if extra_hosts:
        for item in extra_hosts.split(","):
            host_item = item.strip()
            if host_item:
                allowed_hosts.append(host_item)

    return Settings(
        github_token=token,
        allow_write=_parse_bool(os.getenv("GITHUBMCP_ALLOW_WRITE"), default=False),
        github_api_base_url=os.getenv(
            "GITHUB_API_BASE_URL", "https://api.github.com"
        ).rstrip("/"),
        request_timeout_seconds=float(os.getenv("REQUEST_TIMEOUT_SECONDS", "15.0")),
        max_retries=int(os.getenv("MAX_RETRIES", "2")),
        mcp_transport=transport,
        host=os.getenv("HOST", "127.0.0.1").strip() or "127.0.0.1",
        port=int(os.getenv("PORT", "8000")),
        allowed_hosts=allowed_hosts,
        log_level=log_level,  # type: ignore[arg-type]
    )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings for the running process."""
    return load_settings()
