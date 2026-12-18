"""Commit history and commit-detail tools."""

from __future__ import annotations

from collections.abc import Callable

from mcp.server import MCPServer
from pydantic import Field

from githubmcp.exceptions import ValidationError
from githubmcp.github_client import GitHubClient
from githubmcp.models import (
    ChangedFile,
    CommitDetails,
    CommitListResult,
    CommitSummary,
    validate_git_ref,
    validate_repo_ref,
)
from githubmcp.tools import mcp_error_boundary


async def list_commits_impl(
    client: GitHubClient,
    *,
    owner: str,
    repo: str,
    branch: str | None = None,
    limit: int = 20,
    page: int = 1,
) -> CommitListResult:
    """List recent commits for a repository, optionally filtered by branch."""
    cleaned_owner, cleaned_repo = validate_repo_ref(owner, repo)
    cleaned_branch = validate_git_ref(branch) if branch and branch.strip() else None

    if limit < 1 or limit > 100:
        raise ValidationError("limit must be between 1 and 100.")
    if page < 1:
        raise ValidationError("page must be 1 or greater.")

    items = await client.list_commits(
        cleaned_owner,
        cleaned_repo,
        sha=cleaned_branch,
        per_page=limit,
        page=page,
    )

    commits = []
    for item in items:
        commit_obj = item.get("commit", {})
        author_obj = commit_obj.get("author") or {}
        commits.append(
            CommitSummary(
                sha=item["sha"],
                message=commit_obj.get("message", "").splitlines()[0]
                if commit_obj.get("message")
                else "",
                author=author_obj.get("name"),
                date=author_obj.get("date"),
                url=item["html_url"],
            )
        )

    return CommitListResult(
        repository=f"{cleaned_owner}/{cleaned_repo}",
        branch=cleaned_branch,
        returned_count=len(commits),
        commits=commits,
    )


async def get_commit_details_impl(
    client: GitHubClient,
    *,
    owner: str,
    repo: str,
    sha: str,
) -> CommitDetails:
    """Retrieve full commit message, author, stats, and changed files for a commit SHA."""
    cleaned_owner, cleaned_repo = validate_repo_ref(owner, repo)
    cleaned_sha = validate_git_ref(sha)

    data = await client.get_commit(cleaned_owner, cleaned_repo, cleaned_sha)
    commit_obj = data.get("commit", {})
    author_obj = commit_obj.get("author") or {}
    stats = data.get("stats") or {}

    files = [
        ChangedFile(
            filename=file_item["filename"],
            status=file_item.get("status", "modified"),
            additions=file_item.get("additions", 0),
            deletions=file_item.get("deletions", 0),
            changes=file_item.get("changes", 0),
        )
        for file_item in data.get("files", [])
    ]

    return CommitDetails(
        repository=f"{cleaned_owner}/{cleaned_repo}",
        sha=data["sha"],
        message=commit_obj.get("message", ""),
        author=author_obj.get("name"),
        author_email=author_obj.get("email"),
        date=author_obj.get("date"),
        additions=stats.get("additions", 0),
        deletions=stats.get("deletions", 0),
        total_changes=stats.get("total", 0),
        files_changed_count=len(files),
        files=files,
        url=data["html_url"],
    )


def register_commit_tools(
    mcp: MCPServer,
    client_factory: Callable[[], GitHubClient],
) -> None:
    """Register commit tools on the MCP server."""

    @mcp.tool()
    @mcp_error_boundary
    async def list_commits(
        owner: str = Field(..., description="Repository owner or organization."),
        repo: str = Field(..., description="Repository name."),
        branch: str | None = Field(
            default=None, description="Optional branch name, tag, or SHA to list commits from."
        ),
        limit: int = Field(default=20, ge=1, le=100, description="Maximum commits to return."),
        page: int = Field(default=1, ge=1, description="Page number (1-indexed)."),
    ) -> CommitListResult:
        """Retrieve recent commits from a GitHub repository, optionally for a specific branch."""
        return await list_commits_impl(
            client_factory(),
            owner=owner,
            repo=repo,
            branch=branch,
            limit=limit,
            page=page,
        )

    @mcp.tool()
    @mcp_error_boundary
    async def get_commit_details(
        owner: str = Field(..., description="Repository owner or organization."),
        repo: str = Field(..., description="Repository name."),
        sha: str = Field(..., description="Commit SHA (full or short) or ref."),
    ) -> CommitDetails:
        """Retrieve commit message, author, timestamp, changed files, and line statistics."""
        return await get_commit_details_impl(
            client_factory(),
            owner=owner,
            repo=repo,
            sha=sha,
        )
