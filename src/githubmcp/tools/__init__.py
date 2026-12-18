"""Shared helpers and tool-registration exports for GitHubMCP."""

from __future__ import annotations

import functools
import logging
from collections.abc import Awaitable, Callable
from typing import ParamSpec, TypeVar

from mcp.server.mcpserver.exceptions import ToolError

from githubmcp.exceptions import GitHubMCPError

logger = logging.getLogger("githubmcp.tools")

P = ParamSpec("P")
R = TypeVar("R")


def mcp_error_boundary(func: Callable[P, Awaitable[R]]) -> Callable[P, Awaitable[R]]:
    """Convert domain ``GitHubMCPError`` exceptions into safe MCP ``ToolError``s."""

    @functools.wraps(func)
    async def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
        try:
            return await func(*args, **kwargs)
        except GitHubMCPError as exc:
            logger.info("Tool '%s' failed safely: %s", func.__name__, exc.message)
            raise ToolError(exc.message) from exc

    return wrapper
