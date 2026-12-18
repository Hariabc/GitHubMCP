"""Domain exceptions for GitHubMCP."""

from __future__ import annotations


class GitHubMCPError(Exception):
    """Base error for all safe, user-facing failures in GitHubMCP."""

    def __init__(self, message: str, *, status_code: int | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


class ValidationError(GitHubMCPError):
    """Raised when tool input parameters or paths fail validation."""


class AuthorizationError(GitHubMCPError):
    """Raised when authentication fails or write permissions are not enabled."""


class NotFoundError(GitHubMCPError):
    """Raised when a requested repository, file, commit, issue, or PR does not exist."""


class RateLimitError(GitHubMCPError):
    """Raised when GitHub REST API rate limits are exceeded."""


class GitHubAPIError(GitHubMCPError):
    """Raised for upstream GitHub REST API failures or network timeouts."""
