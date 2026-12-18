"""Pull request listing and inspection tools."""

from __future__ import annotations

from collections.abc import Callable
from typing import Literal

from mcp.server import MCPServer
from pydantic import Field

from githubmcp.exceptions import ValidationError
from githubmcp.github_client import GitHubClient
from githubmcp.models import (
    PullRequestDetails,
    PullRequestListResult,
    PullRequestSummary,
    validate_repo_ref,
)
from githubmcp.tools import mcp_error_boundary

_ALLOWED_STATES = {"open", "closed", "all"}


async def list_pull_requests_impl(
    client: GitHubClient,
    *,
    owner: str,
    repo: str,
    state: Literal["open", "closed", "all"] = "open",
    limit: int = 20,
    page: int = 1,
) -> PullRequestListResult:
    """List pull requests for a repository."""
    cleaned_owner, cleaned_repo = validate_repo_ref(owner, repo)
    if state not in _ALLOWED_STATES:
        raise ValidationError("state must be one of: 'open', 'closed', 'all'.")
    if limit < 1 or limit > 100:
        raise ValidationError("limit must be between 1 and 100.")
    if page < 1:
        raise ValidationError("page must be 1 or greater.")

    items = await client.list_pull_requests(
        cleaned_owner,
        cleaned_repo,
        state=state,
        per_page=limit,
        page=page,
    )

    pull_requests = [
        PullRequestSummary(
            number=item["number"],
            title=item["title"],
            state=item["state"],
            author=(item.get("user") or {}).get("login"),
            source_branch=(item.get("head") or {}).get("ref", ""),
            target_branch=(item.get("base") or {}).get("ref", ""),
            draft=bool(item.get("draft", False)),
            created_at=item.get("created_at", ""),
            url=item["html_url"],
        )
        for item in items
    ]

    return PullRequestListResult(
        repository=f"{cleaned_owner}/{cleaned_repo}",
        state=state,
        page=page,
        returned_count=len(pull_requests),
        pull_requests=pull_requests,
    )


async def get_pull_request_details_impl(
    client: GitHubClient,
    *,
    owner: str,
    repo: str,
    pull_number: int,
) -> PullRequestDetails:
    """Retrieve full details and merge metadata for a single pull request."""
    cleaned_owner, cleaned_repo = validate_repo_ref(owner, repo)
    if pull_number < 1:
        raise ValidationError("pull_number must be a positive integer.")

    data = await client.get_pull_request(cleaned_owner, cleaned_repo, pull_number)

    return PullRequestDetails(
        repository=f"{cleaned_owner}/{cleaned_repo}",
        number=data["number"],
        title=data["title"],
        description=data.get("body"),
        author=(data.get("user") or {}).get("login"),
        source_branch=(data.get("head") or {}).get("ref", ""),
        target_branch=(data.get("base") or {}).get("ref", ""),
        status=data["state"],
        draft=bool(data.get("draft", False)),
        merged=bool(data.get("merged", False)),
        mergeable=data.get("mergeable"),
        merge_commit_sha=data.get("merge_commit_sha"),
        merged_by=(data.get("merged_by") or {}).get("login"),
        merged_at=data.get("merged_at"),
        commits_count=data.get("commits", 0),
        additions=data.get("additions", 0),
        deletions=data.get("deletions", 0),
        changed_files=data.get("changed_files", 0),
        url=data["html_url"],
    )


def register_pull_request_tools(
    mcp: MCPServer,
    client_factory: Callable[[], GitHubClient],
) -> None:
    """Register pull request tools on the MCP server."""

    @mcp.tool()
    @mcp_error_boundary
    async def list_pull_requests(
        owner: str = Field(..., description="Repository owner or organization."),
        repo: str = Field(..., description="Repository name."),
        state: Literal["open", "closed", "all"] = Field(
            default="open", description="Filter by PR state: 'open', 'closed', or 'all'."
        ),
        limit: int = Field(default=20, ge=1, le=100, description="Pull requests per page (1-100)."),
        page: int = Field(default=1, ge=1, description="Page number (1-indexed)."),
    ) -> PullRequestListResult:
        """List pull requests for a GitHub repository with pagination."""
        return await list_pull_requests_impl(
            client_factory(),
            owner=owner,
            repo=repo,
            state=state,
            limit=limit,
            page=page,
        )

    @mcp.tool()
    @mcp_error_boundary
    async def get_pull_request_details(
        owner: str = Field(..., description="Repository owner or organization."),
        repo: str = Field(..., description="Repository name."),
        pull_number: int = Field(..., ge=1, description="Pull request number (positive integer)."),
    ) -> PullRequestDetails:
        """Get pull request details including branches, status, diff stats, and merge metadata."""
        return await get_pull_request_details_impl(
            client_factory(),
            owner=owner,
            repo=repo,
            pull_number=pull_number,
        )
