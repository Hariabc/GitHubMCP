"""GitHubMCP — GitHub Repository Management MCP Server."""

from __future__ import annotations

import argparse
import logging

import uvicorn
from mcp.server import MCPServer
from mcp.server.transport_security import TransportSecuritySettings
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from githubmcp import __version__
from githubmcp.config import Settings, get_settings
from githubmcp.github_client import GitHubClient
from githubmcp.logging_config import configure_logging
from githubmcp.prompts import register_prompts
from githubmcp.resources import register_resources
from githubmcp.tools.commits import register_commit_tools
from githubmcp.tools.files import register_file_tools
from githubmcp.tools.issues import register_issue_tools
from githubmcp.tools.pull_requests import register_pull_request_tools
from githubmcp.tools.repositories import register_repository_tools

logger = logging.getLogger("githubmcp")


def create_server(settings: Settings | None = None) -> MCPServer:
    """Create and configure the GitHubMCP server with tools, resources, and prompts."""
    resolved_settings = settings or get_settings()

    server = MCPServer(
        name="githubmcp",
        title="GitHubMCP",
        version=__version__,
        log_level=resolved_settings.log_level,
        instructions=(
            "GitHub Repository Management MCP Server. "
            "Use repository, commit, file, issue, and pull request tools to inspect GitHub "
            "repositories. Write tools (create_issue, add_issue_comment) require "
            "GITHUBMCP_ALLOW_WRITE=true, GITHUB_TOKEN, and explicit confirm=True."
        ),
    )

    def _get_settings() -> Settings:
        return resolved_settings

    def _get_client() -> GitHubClient:
        return GitHubClient(resolved_settings)

    register_repository_tools(server, _get_client)
    register_commit_tools(server, _get_client)
    register_file_tools(server, _get_client)
    register_issue_tools(server, _get_client, _get_settings)
    register_pull_request_tools(server, _get_client)
    register_resources(server, _get_client, _get_settings)
    register_prompts(server)

    def _status_payload() -> dict[str, object]:
        return {
            "status": "ok",
            "name": "GitHubMCP",
            "version": __version__,
            "transport": resolved_settings.mcp_transport,
            "mode": "read-write" if resolved_settings.is_write_enabled else "read-only",
        }

    @server.custom_route("/", methods=["GET"])
    async def root_info(_request: Request) -> Response:
        """Informational root endpoint for browsers visiting the hosted service URL."""
        return JSONResponse(
            {
                **_status_payload(),
                "description": "GitHub Repository Management MCP Server",
                "endpoints": {
                    "mcp": resolved_settings.mcp_path,
                    "health": "/health",
                },
            }
        )

    @server.custom_route("/health", methods=["GET"])
    async def health_check(_request: Request) -> Response:
        """Liveness probe for local checks and Render free web service health monitoring."""
        return JSONResponse(_status_payload())

    return server


def create_http_app(settings: Settings | None = None) -> Starlette:
    """Create a stateless Streamable HTTP ASGI application for hosted deployments."""
    resolved_settings = settings or get_settings()
    server = create_server(resolved_settings)
    security = TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=resolved_settings.allowed_hosts,
    )
    return server.streamable_http_app(
        streamable_http_path=resolved_settings.mcp_path,
        stateless_http=True,
        json_response=True,
        transport_security=security,
        host=resolved_settings.host,
    )


mcp = create_server()


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run GitHubMCP server.")
    parser.add_argument(
        "--transport",
        choices=["stdio", "streamable-http"],
        default=None,
        help="Transport protocol (overrides MCP_TRANSPORT env var).",
    )
    parser.add_argument("--host", default=None, help="Bind host for streamable-http.")
    parser.add_argument("--port", type=int, default=None, help="Bind port for streamable-http.")
    return parser.parse_args()


def main() -> None:
    """Start GitHubMCP in either local STDIO or hosted Streamable HTTP mode."""
    args = _parse_args()
    base_settings = get_settings()
    updates: dict[str, object] = {}
    if args.transport is not None:
        updates["mcp_transport"] = args.transport
    if args.host is not None:
        updates["host"] = args.host
    if args.port is not None:
        updates["port"] = args.port

    settings = base_settings.model_copy(update=updates) if updates else base_settings

    configure_logging(
        level=settings.log_level,
        secret_token=settings.token_value,
        transport=settings.mcp_transport,
    )

    logger.info(
        "Starting GitHubMCP v%s (transport=%s, write_enabled=%s)",
        __version__,
        settings.mcp_transport,
        settings.is_write_enabled,
    )

    if settings.mcp_transport == "streamable-http":
        app = create_http_app(settings)
        uvicorn.run(
            app,
            host=settings.host,
            port=settings.port,
            log_level=settings.log_level.lower(),
        )
    else:
        server = create_server(settings)
        server.run(transport="stdio")


if __name__ == "__main__":
    main()
