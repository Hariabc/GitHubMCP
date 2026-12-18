"""Repository discovery, metadata, and branch tools."""

from __future__ import annotations

from collections.abc import Callable
from typing import Literal

from mcp.server import MCPServer
from pydantic import Field

from githubmcp.exceptions import ValidationError
from githubmcp.github_client import GitHubClient
from githubmcp.models import (
    BranchInfo,
    BranchListResult,
    RepositoryInfo,
    RepositorySummary,
    SearchRepositoriesResult,
    validate_repo_ref,
)
from githubmcp.tools import mcp_error_boundary

_ALLOWED_SORTS = {"stars", "forks", "help-wanted-issues", "updated"}


async def search_repositories_impl(
    client: GitHubClient,
    *,
    query: str,
    language: str | None = None,
    sort: Literal["stars", "forks", "help-wanted-issues", "updated"] | None = "stars",
    limit: int = 10,
) -> SearchRepositoriesResult:
    """Search public GitHub repositories with optional language filter and sorting."""
    cleaned_query = query.strip()
    if not cleaned_query:
        raise ValidationError("Search query cannot be empty.")

    if limit < 1 or limit > 50:
        raise ValidationError("limit must be between 1 and 50.")

    if sort is not None and sort not in _ALLOWED_SORTS:
        raise ValidationError(
            f"Unsupported sort '{sort}'. Allowed values: {', '.join(sorted(_ALLOWED_SORTS))}."
        )

    effective_query = cleaned_query
    if language and language.strip():
        lang_token = language.strip().replace(" ", "")
        effective_query = f"{cleaned_query} language:{lang_token}"

    data = await client.search_repositories(query=effective_query, sort=sort, per_page=limit)
    items = data.get("items", [])

    repositories = [
        RepositorySummary(
            full_name=item["full_name"],
            owner=item["owner"]["login"],
            name=item["name"],
            description=item.get("description"),
            language=item.get("language"),
            stars=item.get("stargazers_count", 0),
            forks=item.get("forks_count", 0),
            url=item["html_url"],
        )
        for item in items
    ]

    return SearchRepositoriesResult(
        query=effective_query,
        total_count=data.get("total_count", len(repositories)),
        returned_count=len(repositories),
        repositories=repositories,
    )


async def get_repository_info_impl(
    client: GitHubClient,
    *,
    owner: str,
    repo: str,
) -> RepositoryInfo:
    """Retrieve structured metadata for a GitHub repository."""
    cleaned_owner, cleaned_repo = validate_repo_ref(owner, repo)
    data = await client.get_repository(cleaned_owner, cleaned_repo)

    return RepositoryInfo(
        name=data["name"],
        owner=data["owner"]["login"],
        full_name=data["full_name"],
        description=data.get("description"),
        stars=data.get("stargazers_count", 0),
        forks=data.get("forks_count", 0),
        open_issues=data.get("open_issues_count", 0),
        language=data.get("language"),
        default_branch=data.get("default_branch", "main"),
        is_private=bool(data.get("private", False)),
        url=data["html_url"],
    )


async def list_branches_impl(
    client: GitHubClient,
    *,
    owner: str,
    repo: str,
    limit: int = 30,
    page: int = 1,
) -> BranchListResult:
    """List branches for a GitHub repository."""
    cleaned_owner, cleaned_repo = validate_repo_ref(owner, repo)
    if limit < 1 or limit > 100:
        raise ValidationError("limit must be between 1 and 100.")
    if page < 1:
        raise ValidationError("page must be 1 or greater.")

    items = await client.list_branches(cleaned_owner, cleaned_repo, per_page=limit, page=page)
    branches = [
        BranchInfo(
            name=item["name"],
            commit_sha=item["commit"]["sha"],
            protected=bool(item.get("protected", False)),
        )
        for item in items
    ]

    return BranchListResult(
        repository=f"{cleaned_owner}/{cleaned_repo}",
        page=page,
        returned_count=len(branches),
        branches=branches,
    )


def register_repository_tools(
    mcp: MCPServer,
    client_factory: Callable[[], GitHubClient],
) -> None:
    """Register repository tools on the MCP server."""

    @mcp.tool()
    @mcp_error_boundary
    async def search_repositories(
        query: str = Field(..., description="Search keywords (e.g., 'mcp server')."),
        language: str | None = Field(
            default=None, description="Optional programming language filter (e.g., 'python')."
        ),
        sort: Literal["stars", "forks", "help-wanted-issues", "updated"] | None = Field(
            default="stars",
            description="Sort order: 'stars', 'forks', 'help-wanted-issues', or 'updated'.",
        ),
        limit: int = Field(default=10, ge=1, le=50, description="Maximum repositories to return."),
    ) -> SearchRepositoriesResult:
        """Search public GitHub repositories by keywords, language, and sort order."""
        return await search_repositories_impl(
            client_factory(),
            query=query,
            language=language,
            sort=sort,
            limit=limit,
        )

    @mcp.tool()
    @mcp_error_boundary
    async def get_repository_info(
        owner: str = Field(..., description="Repository owner or organization (e.g., 'octocat')."),
        repo: str = Field(..., description="Repository name (e.g., 'Hello-World')."),
    ) -> RepositoryInfo:
        """Get repository details including description, stars, forks, language, and URL."""
        return await get_repository_info_impl(client_factory(), owner=owner, repo=repo)

    @mcp.tool()
    @mcp_error_boundary
    async def list_branches(
        owner: str = Field(..., description="Repository owner or organization."),
        repo: str = Field(..., description="Repository name."),
        limit: int = Field(default=30, ge=1, le=100, description="Branches per page (1-100)."),
        page: int = Field(default=1, ge=1, description="Page number (1-indexed)."),
    ) -> BranchListResult:
        """List branches and their latest commit SHAs for a repository."""
        return await list_branches_impl(
            client_factory(),
            owner=owner,
            repo=repo,
            limit=limit,
            page=page,
        )
