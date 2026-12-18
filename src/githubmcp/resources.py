"""MCP resources exposing read-only repository context."""

from __future__ import annotations

import json
from collections.abc import Callable

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ResourceError

from githubmcp import __version__
from githubmcp.config import Settings
from githubmcp.exceptions import GitHubMCPError, NotFoundError
from githubmcp.github_client import GitHubClient
from githubmcp.tools.commits import list_commits_impl
from githubmcp.tools.files import get_file_contents_impl
from githubmcp.tools.repositories import get_repository_info_impl


async def read_repository_overview(client: GitHubClient, owner: str, repo: str) -> str:
    """Return JSON-formatted repository metadata for a resource URI."""
    info = await get_repository_info_impl(client, owner=owner, repo=repo)
    return info.model_dump_json(indent=2)


async def read_repository_readme(client: GitHubClient, owner: str, repo: str) -> str:
    """Return decoded README contents, checking common README filenames."""
    for candidate in ("README.md", "README.rst", "README.txt", "README"):
        try:
            file_res = await get_file_contents_impl(
                client,
                owner=owner,
                repo=repo,
                path=candidate,
            )
            return file_res.content
        except NotFoundError:
            continue
    raise NotFoundError(f"No README file found in '{owner}/{repo}'.")


async def read_recent_commits(client: GitHubClient, owner: str, repo: str) -> str:
    """Return JSON-formatted recent commits (latest 10) for a repository."""
    commits = await list_commits_impl(client, owner=owner, repo=repo, limit=10)
    return commits.model_dump_json(indent=2)


def register_resources(
    mcp: MCPServer,
    client_factory: Callable[[], GitHubClient],
    settings_factory: Callable[[], Settings],
) -> None:
    """Register static and templated MCP resources."""

    @mcp.resource(
        "github://server/info",
        name="server_info",
        title="GitHubMCP Server Info",
        description="Current GitHubMCP server version, transport, and authorization mode.",
        mime_type="application/json",
    )
    def server_info_resource() -> str:
        settings = settings_factory()
        payload = {
            "name": "GitHubMCP",
            "version": __version__,
            "transport": settings.mcp_transport,
            "mode": "read-write" if settings.is_write_enabled else "read-only",
            "has_token": settings.token_value is not None,
        }
        return json.dumps(payload, indent=2)

    @mcp.resource(
        "github://repo/{owner}/{repo}/overview",
        name="repository_overview",
        title="Repository Overview",
        description="Metadata overview (stars, forks, language, default branch) for a repository.",
        mime_type="application/json",
    )
    async def repository_overview_resource(owner: str, repo: str) -> str:
        try:
            return await read_repository_overview(client_factory(), owner, repo)
        except GitHubMCPError as exc:
            raise ResourceError(exc.message) from exc

    @mcp.resource(
        "github://repo/{owner}/{repo}/readme",
        name="repository_readme",
        title="Repository README",
        description="Decoded README file contents for a repository.",
        mime_type="text/markdown",
    )
    async def repository_readme_resource(owner: str, repo: str) -> str:
        try:
            return await read_repository_readme(client_factory(), owner, repo)
        except GitHubMCPError as exc:
            raise ResourceError(exc.message) from exc

    @mcp.resource(
        "github://repo/{owner}/{repo}/commits",
        name="recent_commit_history",
        title="Recent Commit History",
        description="Latest 10 commits on the default branch of a repository.",
        mime_type="application/json",
    )
    async def recent_commits_resource(owner: str, repo: str) -> str:
        try:
            return await read_recent_commits(client_factory(), owner, repo)
        except GitHubMCPError as exc:
            raise ResourceError(exc.message) from exc
