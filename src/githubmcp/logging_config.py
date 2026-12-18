"""Structured logging configuration with secret redaction for GitHubMCP."""

from __future__ import annotations

import logging
import re
import sys
from typing import TextIO

_GITHUB_TOKEN_PATTERN = re.compile(
    r"\b(?:gh[pousr]_[A-Za-z0-9_]{10,}|github_pat_[A-Za-z0-9_]{10,})\b"
)


def redact_secrets(text: str, explicit_token: str | None = None) -> str:
    """Mask any GitHub token values in log strings."""
    cleaned = text
    if explicit_token:
        cleaned = cleaned.replace(explicit_token, "[REDACTED]")
    return _GITHUB_TOKEN_PATTERN.sub("[REDACTED]", cleaned)


class SecretRedactingFilter(logging.Filter):
    """Logging filter that strips configured and pattern-matched GitHub tokens."""

    def __init__(self, secret_token: str | None = None) -> None:
        super().__init__()
        self._secret_token = secret_token

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = redact_secrets(record.msg, self._secret_token)
        if record.args:
            if isinstance(record.args, tuple):
                record.args = tuple(
                    redact_secrets(arg, self._secret_token) if isinstance(arg, str) else arg
                    for arg in record.args
                )
            elif isinstance(record.args, dict):
                record.args = {
                    key: redact_secrets(val, self._secret_token) if isinstance(val, str) else val
                    for key, val in record.args.items()
                }
        return True


def configure_logging(
    level: str = "INFO",
    *,
    secret_token: str | None = None,
    transport: str = "stdio",
) -> logging.Logger:
    """Configure root logging safely for either local STDIO or hosted HTTP mode.

    In STDIO mode, logs must go to stderr so stdout remains reserved for JSON-RPC.
    In Streamable HTTP mode (hosted on Render), logs go to stdout.
    """
    stream: TextIO = sys.stdout if transport == "streamable-http" else sys.stderr
    numeric_level = getattr(logging, level.upper(), logging.INFO)

    handler = logging.StreamHandler(stream)
    handler.setFormatter(
        logging.Formatter("%(asctime)s | %(levelname)s | %(name)s | %(message)s")
    )
    handler.addFilter(SecretRedactingFilter(secret_token))

    root_logger = logging.getLogger()
    root_logger.handlers.clear()
    root_logger.setLevel(numeric_level)
    root_logger.addHandler(handler)

    # Prevent verbose third-party HTTP logging unless explicitly debugging.
    if numeric_level > logging.DEBUG:
        logging.getLogger("httpx").setLevel(logging.WARNING)
        logging.getLogger("httpcore").setLevel(logging.WARNING)

    return logging.getLogger("githubmcp")
