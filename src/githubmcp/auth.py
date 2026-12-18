"""Authorization and write-operation safeguards for GitHubMCP."""

from __future__ import annotations

import logging

from githubmcp.config import Settings
from githubmcp.exceptions import AuthorizationError

audit_logger = logging.getLogger("githubmcp.audit")


def ensure_write_authorized(settings: Settings, *, confirm: bool, action: str) -> None:
    """Verify write access is explicitly configured and confirmed for an action.

    Write operations are blocked unless:
    1. ``GITHUBMCP_ALLOW_WRITE`` is enabled.
    2. ``GITHUB_TOKEN`` is configured.
    3. The caller passes ``confirm=True``.
    """
    if not settings.allow_write:
        raise AuthorizationError(
            "Server is running in read-only mode. "
            "Set GITHUBMCP_ALLOW_WRITE=true to enable write operations."
        )

    if settings.token_value is None:
        raise AuthorizationError(
            "Write operations require GITHUB_TOKEN to be configured in the environment."
        )

    if not confirm:
        raise AuthorizationError(
            f"Explicit confirmation required: pass confirm=True to execute '{action}'."
        )


def log_write_audit(action: str, target: str, outcome: str) -> None:
    """Record an audit log line for write actions without exposing secrets."""
    audit_logger.info("WRITE_AUDIT action=%s target=%s outcome=%s", action, target, outcome)
