"""Repository file reading tool with safe decoding and path validation."""

from __future__ import annotations

import base64
import binascii
from collections.abc import Callable

from mcp.server import MCPServer
from pydantic import Field

from githubmcp.exceptions import ValidationError
from githubmcp.github_client import GitHubClient
from githubmcp.models import (
    FileContentsResult,
    validate_git_ref,
    validate_repo_file_path,
    validate_repo_ref,
)
from githubmcp.tools import mcp_error_boundary

# GitHub Contents API returns inline base64 content only for files up to 1 MB.
_MAX_INLINE_FILE_BYTES = 1_000_000


async def get_file_contents_impl(
    client: GitHubClient,
    *,
    owner: str,
    repo: str,
    path: str,
    ref: str | None = None,
) -> FileContentsResult:
    """Fetch and safely UTF-8 decode a repository file."""
    cleaned_owner, cleaned_repo = validate_repo_ref(owner, repo)
    cleaned_path = validate_repo_file_path(path)
    cleaned_ref = validate_git_ref(ref) if ref and ref.strip() else None

    data = await client.get_contents(cleaned_owner, cleaned_repo, cleaned_path, ref=cleaned_ref)

    if isinstance(data, list):
        raise ValidationError(
            f"'{cleaned_path}' is a directory, not a file. Specify a file path inside it."
        )

    item_type = data.get("type")
    if item_type != "file":
        raise ValidationError(
            f"'{cleaned_path}' has type '{item_type}', which cannot be read as a regular file."
        )

    size_bytes = int(data.get("size", 0))
    if size_bytes > _MAX_INLINE_FILE_BYTES:
        raise ValidationError(
            f"File '{cleaned_path}' is {size_bytes} bytes, exceeding the 1 MB limit "
            "for inline GitHub Contents API retrieval."
        )

    encoding = data.get("encoding")
    encoded_content = data.get("content")
    if encoding != "base64" or not isinstance(encoded_content, str):
        raise ValidationError(
            f"File '{cleaned_path}' could not be retrieved inline "
            "(too large or unsupported encoding)."
        )

    try:
        raw_bytes = base64.b64decode(encoded_content, validate=False)
        decoded_text = raw_bytes.decode("utf-8")
    except (binascii.Error, UnicodeDecodeError) as exc:
        raise ValidationError(
            f"File '{cleaned_path}' appears to be binary or is not valid UTF-8 text."
        ) from exc

    return FileContentsResult(
        repository=f"{cleaned_owner}/{cleaned_repo}",
        path=data.get("path", cleaned_path),
        ref=cleaned_ref,
        size_bytes=size_bytes,
        encoding="utf-8",
        sha=data["sha"],
        content=decoded_text,
        url=data.get("html_url", ""),
    )


def register_file_tools(
    mcp: MCPServer,
    client_factory: Callable[[], GitHubClient],
) -> None:
    """Register file-content tools on the MCP server."""

    @mcp.tool()
    @mcp_error_boundary
    async def get_file_contents(
        owner: str = Field(..., description="Repository owner or organization."),
        repo: str = Field(..., description="Repository name."),
        path: str = Field(..., description="Repository-relative file path (e.g., 'README.md')."),
        ref: str | None = Field(
            default=None,
            description="Optional branch, tag, or commit SHA (defaults to default branch).",
        ),
    ) -> FileContentsResult:
        """Read and UTF-8 decode a text file from a GitHub repository (up to 1 MB)."""
        return await get_file_contents_impl(
            client_factory(),
            owner=owner,
            repo=repo,
            path=path,
            ref=ref,
        )
