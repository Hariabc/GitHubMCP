"""Async HTTPX client for the GitHub REST API v3."""

from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime
from typing import Any

import httpx

from githubmcp import __version__
from githubmcp.config import Settings
from githubmcp.exceptions import (
    AuthorizationError,
    GitHubAPIError,
    NotFoundError,
    RateLimitError,
    ValidationError,
)

logger = logging.getLogger("githubmcp.github_client")

_TRANSIENT_STATUS_CODES = {502, 503, 504}


class GitHubClient:
    """Thin async wrapper around the official GitHub REST API.

    Handles authentication headers, timeouts, bounded retries for transient
    network/5xx errors, rate-limit detection, and safe error translation.
    """

    def __init__(
        self,
        settings: Settings,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._settings = settings
        self._transport = transport

    def _build_headers(self) -> dict[str, str]:
        headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": f"GitHubMCP/{__version__}",
        }
        token = self._settings.token_value
        if token:
            headers["Authorization"] = f"Bearer {token}"
        return headers

    def _new_client(self) -> httpx.AsyncClient:
        timeout = httpx.Timeout(
            timeout=self._settings.request_timeout_seconds,
            connect=min(5.0, self._settings.request_timeout_seconds),
        )
        return httpx.AsyncClient(
            base_url=self._settings.github_api_base_url,
            headers=self._build_headers(),
            timeout=timeout,
            transport=self._transport,
        )

    @staticmethod
    def _extract_error_message(response: httpx.Response) -> str:
        try:
            payload = response.json()
            if isinstance(payload, dict) and isinstance(payload.get("message"), str):
                return payload["message"]
        except ValueError:
            pass
        return f"HTTP {response.status_code}"

    @staticmethod
    def _build_rate_limit_error(response: httpx.Response) -> RateLimitError:
        retry_after = response.headers.get("Retry-After")
        reset_epoch = response.headers.get("X-RateLimit-Reset")

        hint = "Please retry later or configure a GITHUB_TOKEN for higher limits."
        if retry_after:
            hint = f"Retry after {retry_after} seconds."
        elif reset_epoch and reset_epoch.isdigit():
            reset_dt = datetime.fromtimestamp(int(reset_epoch), tz=UTC)
            hint = f"Rate limit resets at {reset_dt.strftime('%Y-%m-%d %H:%M:%S UTC')}."

        return RateLimitError(
            f"GitHub API rate limit exceeded. {hint}",
            status_code=response.status_code,
        )

    def _raise_for_status(self, response: httpx.Response, path: str) -> None:
        status = response.status_code
        if 200 <= status < 300:
            return

        remaining = response.headers.get("X-RateLimit-Remaining")
        if status == 429 or (status == 403 and remaining == "0"):
            raise self._build_rate_limit_error(response)

        detail = self._extract_error_message(response)
        if status == 401:
            raise AuthorizationError(
                "GitHub authentication failed. Verify that GITHUB_TOKEN is valid and not expired.",
                status_code=401,
            )
        if status == 403:
            raise AuthorizationError(
                f"GitHub denied access to '{path}': {detail}",
                status_code=403,
            )
        if status == 404:
            raise NotFoundError(f"GitHub resource not found: '{path}'.", status_code=404)
        if status in {400, 422}:
            raise ValidationError(
                f"GitHub rejected the request for '{path}': {detail}",
                status_code=status,
            )
        raise GitHubAPIError(
            f"GitHub API returned unexpected error ({status}) for '{path}': {detail}",
            status_code=status,
        )

    async def _request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json_body: dict[str, Any] | None = None,
        allow_retry: bool = True,
    ) -> Any:
        attempts = (self._settings.max_retries + 1) if allow_retry else 1
        last_error: Exception | None = None

        async with self._new_client() as client:
            for attempt in range(attempts):
                try:
                    response = await client.request(
                        method=method,
                        url=path,
                        params=params,
                        json=json_body,
                    )
                except (httpx.TimeoutException, httpx.NetworkError) as exc:
                    last_error = exc
                    logger.warning(
                        "Transient HTTPX error on %s %s (attempt %d/%d): %s",
                        method,
                        path,
                        attempt + 1,
                        attempts,
                        type(exc).__name__,
                    )
                    if attempt + 1 < attempts:
                        await asyncio.sleep(0.5 * (2**attempt))
                        continue
                    raise GitHubAPIError(
                        f"Network failure while contacting GitHub API ({type(exc).__name__})."
                    ) from exc

                if response.status_code in _TRANSIENT_STATUS_CODES and attempt + 1 < attempts:
                    logger.warning(
                        "Transient GitHub %d on %s %s (attempt %d/%d)",
                        response.status_code,
                        method,
                        path,
                        attempt + 1,
                        attempts,
                    )
                    await asyncio.sleep(0.5 * (2**attempt))
                    continue

                self._raise_for_status(response, path)
                return response.json()

        raise GitHubAPIError(f"GitHub API request failed after retries: {last_error}")

    # --- Repository Endpoints ---

    async def search_repositories(
        self,
        *,
        query: str,
        sort: str | None = None,
        per_page: int = 10,
    ) -> dict[str, Any]:
        params: dict[str, Any] = {"q": query, "per_page": per_page}
        if sort:
            params["sort"] = sort
        return await self._request("GET", "/search/repositories", params=params)

    async def get_repository(self, owner: str, repo: str) -> dict[str, Any]:
        return await self._request("GET", f"/repos/{owner}/{repo}")

    async def list_branches(
        self,
        owner: str,
        repo: str,
        *,
        per_page: int = 30,
        page: int = 1,
    ) -> list[dict[str, Any]]:
        return await self._request(
            "GET",
            f"/repos/{owner}/{repo}/branches",
            params={"per_page": per_page, "page": page},
        )

    # --- Commit Endpoints ---

    async def list_commits(
        self,
        owner: str,
        repo: str,
        *,
        sha: str | None = None,
        per_page: int = 20,
        page: int = 1,
    ) -> list[dict[str, Any]]:
        params: dict[str, Any] = {"per_page": per_page, "page": page}
        if sha:
            params["sha"] = sha
        return await self._request("GET", f"/repos/{owner}/{repo}/commits", params=params)

    async def get_commit(self, owner: str, repo: str, sha: str) -> dict[str, Any]:
        return await self._request("GET", f"/repos/{owner}/{repo}/commits/{sha}")

    # --- Content Endpoints ---

    async def get_contents(
        self,
        owner: str,
        repo: str,
        path: str,
        *,
        ref: str | None = None,
    ) -> Any:
        params = {"ref": ref} if ref else None
        return await self._request("GET", f"/repos/{owner}/{repo}/contents/{path}", params=params)

    # --- Issue Endpoints ---

    async def list_issues(
        self,
        owner: str,
        repo: str,
        *,
        state: str = "open",
        labels: str | None = None,
        per_page: int = 20,
        page: int = 1,
    ) -> list[dict[str, Any]]:
        params: dict[str, Any] = {"state": state, "per_page": per_page, "page": page}
        if labels:
            params["labels"] = labels
        return await self._request("GET", f"/repos/{owner}/{repo}/issues", params=params)

    async def get_issue(self, owner: str, repo: str, issue_number: int) -> dict[str, Any]:
        return await self._request("GET", f"/repos/{owner}/{repo}/issues/{issue_number}")

    async def create_issue(
        self,
        owner: str,
        repo: str,
        *,
        title: str,
        body: str | None = None,
        labels: list[str] | None = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {"title": title}
        if body is not None:
            payload["body"] = body
        if labels:
            payload["labels"] = labels
        return await self._request(
            "POST",
            f"/repos/{owner}/{repo}/issues",
            json_body=payload,
            allow_retry=False,
        )

    async def add_issue_comment(
        self,
        owner: str,
        repo: str,
        issue_number: int,
        *,
        body: str,
    ) -> dict[str, Any]:
        return await self._request(
            "POST",
            f"/repos/{owner}/{repo}/issues/{issue_number}/comments",
            json_body={"body": body},
            allow_retry=False,
        )

    # --- Pull Request Endpoints ---

    async def list_pull_requests(
        self,
        owner: str,
        repo: str,
        *,
        state: str = "open",
        per_page: int = 20,
        page: int = 1,
    ) -> list[dict[str, Any]]:
        return await self._request(
            "GET",
            f"/repos/{owner}/{repo}/pulls",
            params={"state": state, "per_page": per_page, "page": page},
        )

    async def get_pull_request(self, owner: str, repo: str, pull_number: int) -> dict[str, Any]:
        return await self._request("GET", f"/repos/{owner}/{repo}/pulls/{pull_number}")
