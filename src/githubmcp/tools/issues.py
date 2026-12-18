"""Issue listing, inspection, creation, and commenting tools."""

from __future__ import annotations

from collections.abc import Callable
from typing import Annotated, Literal

from mcp.server import MCPServer
from pydantic import Field

from githubmcp.auth import ensure_write_authorized, log_write_audit
from githubmcp.config import Settings
from githubmcp.exceptions import ValidationError
from githubmcp.github_client import GitHubClient
from githubmcp.models import (
    CreatedIssueResult,
    IssueCommentResult,
    IssueDetails,
    IssueListResult,
    IssueSummary,
    validate_repo_ref,
)
from githubmcp.tools import mcp_error_boundary

_ALLOWED_STATES = {"open", "closed", "all"}
_MAX_BODY_CHARS = 65_536


async def list_issues_impl(
    client: GitHubClient,
    *,
    owner: str,
    repo: str,
    state: Literal["open", "closed", "all"] = "open",
    labels: str | None = None,
    limit: int = 20,
    page: int = 1,
) -> IssueListResult:
    """List repository issues (excluding pull requests)."""
    cleaned_owner, cleaned_repo = validate_repo_ref(owner, repo)
    if state not in _ALLOWED_STATES:
        raise ValidationError("state must be one of: 'open', 'closed', 'all'.")
    if limit < 1 or limit > 100:
        raise ValidationError("limit must be between 1 and 100.")
    if page < 1:
        raise ValidationError("page must be 1 or greater.")

    cleaned_labels = labels.strip() if labels and labels.strip() else None
    items = await client.list_issues(
        cleaned_owner,
        cleaned_repo,
        state=state,
        labels=cleaned_labels,
        per_page=limit,
        page=page,
    )

    # GitHub's /issues endpoint includes pull requests; filter them out cleanly.
    issues = [
        IssueSummary(
            number=item["number"],
            title=item["title"],
            state=item["state"],
            author=(item.get("user") or {}).get("login"),
            labels=[lbl["name"] for lbl in item.get("labels", []) if isinstance(lbl, dict)],
            comments_count=item.get("comments", 0),
            created_at=item.get("created_at", ""),
            url=item["html_url"],
        )
        for item in items
        if "pull_request" not in item
    ]

    return IssueListResult(
        repository=f"{cleaned_owner}/{cleaned_repo}",
        state=state,
        page=page,
        returned_count=len(issues),
        issues=issues,
    )


async def get_issue_details_impl(
    client: GitHubClient,
    *,
    owner: str,
    repo: str,
    issue_number: int,
) -> IssueDetails:
    """Retrieve full details for a single repository issue."""
    cleaned_owner, cleaned_repo = validate_repo_ref(owner, repo)
    if issue_number < 1:
        raise ValidationError("issue_number must be a positive integer.")

    data = await client.get_issue(cleaned_owner, cleaned_repo, issue_number)
    if "pull_request" in data:
        raise ValidationError(
            f"#{issue_number} is a pull request, not an issue. "
            "Use get_pull_request_details instead."
        )

    return IssueDetails(
        repository=f"{cleaned_owner}/{cleaned_repo}",
        number=data["number"],
        title=data["title"],
        description=data.get("body"),
        author=(data.get("user") or {}).get("login"),
        labels=[lbl["name"] for lbl in data.get("labels", []) if isinstance(lbl, dict)],
        assignees=[usr["login"] for usr in data.get("assignees", []) if isinstance(usr, dict)],
        status=data["state"],
        comments_count=data.get("comments", 0),
        created_at=data.get("created_at", ""),
        updated_at=data.get("updated_at", ""),
        url=data["html_url"],
    )


async def create_issue_impl(
    client: GitHubClient,
    settings: Settings,
    *,
    owner: str,
    repo: str,
    title: str,
    body: str | None = None,
    labels: list[str] | None = None,
    confirm: bool = False,
) -> CreatedIssueResult:
    """Create a GitHub issue after checking write authorization and confirmation."""
    cleaned_owner, cleaned_repo = validate_repo_ref(owner, repo)
    ensure_write_authorized(settings, confirm=confirm, action="create_issue")

    cleaned_title = title.strip()
    if not cleaned_title:
        raise ValidationError("Issue title cannot be empty.")
    if len(cleaned_title) > 256:
        raise ValidationError("Issue title cannot exceed 256 characters.")

    cleaned_body = body.strip() if body is not None else None
    if cleaned_body is not None and len(cleaned_body) > _MAX_BODY_CHARS:
        raise ValidationError(f"Issue body cannot exceed {_MAX_BODY_CHARS} characters.")

    cleaned_labels = [lbl.strip() for lbl in labels if lbl.strip()] if labels else None

    data = await client.create_issue(
        cleaned_owner,
        cleaned_repo,
        title=cleaned_title,
        body=cleaned_body,
        labels=cleaned_labels,
    )
    target = f"{cleaned_owner}/{cleaned_repo}#{data['number']}"
    log_write_audit("create_issue", target, "success")

    return CreatedIssueResult(
        repository=f"{cleaned_owner}/{cleaned_repo}",
        number=data["number"],
        title=data["title"],
        state=data["state"],
        url=data["html_url"],
    )


async def add_issue_comment_impl(
    client: GitHubClient,
    settings: Settings,
    *,
    owner: str,
    repo: str,
    issue_number: int,
    body: str,
    confirm: bool = False,
) -> IssueCommentResult:
    """Post a comment on an existing GitHub issue after write authorization checks."""
    cleaned_owner, cleaned_repo = validate_repo_ref(owner, repo)
    ensure_write_authorized(settings, confirm=confirm, action="add_issue_comment")

    if issue_number < 1:
        raise ValidationError("issue_number must be a positive integer.")

    cleaned_body = body.strip()
    if not cleaned_body:
        raise ValidationError("Comment body cannot be empty.")
    if len(cleaned_body) > _MAX_BODY_CHARS:
        raise ValidationError(f"Comment body cannot exceed {_MAX_BODY_CHARS} characters.")

    data = await client.add_issue_comment(
        cleaned_owner,
        cleaned_repo,
        issue_number,
        body=cleaned_body,
    )
    target = f"{cleaned_owner}/{cleaned_repo}#{issue_number}"
    log_write_audit("add_issue_comment", target, "success")

    return IssueCommentResult(
        repository=f"{cleaned_owner}/{cleaned_repo}",
        issue_number=issue_number,
        comment_id=data["id"],
        author=(data.get("user") or {}).get("login"),
        body=data["body"],
        url=data["html_url"],
    )


def register_issue_tools(
    mcp: MCPServer,
    client_factory: Callable[[], GitHubClient],
    settings_factory: Callable[[], Settings],
) -> None:
    """Register issue read and write tools on the MCP server."""

    @mcp.tool()
    @mcp_error_boundary
    async def list_issues(
        owner: str = Field(..., description="Repository owner or organization."),
        repo: str = Field(..., description="Repository name."),
        state: Literal["open", "closed", "all"] = Field(
            default="open", description="Filter by issue state: 'open', 'closed', or 'all'."
        ),
        labels: str | None = Field(
            default=None, description="Optional comma-separated label names (e.g., 'bug,docs')."
        ),
        limit: int = Field(default=20, ge=1, le=100, description="Issues per page (1-100)."),
        page: int = Field(default=1, ge=1, description="Page number (1-indexed)."),
    ) -> IssueListResult:
        """List issues in a GitHub repository (excluding pull requests)."""
        return await list_issues_impl(
            client_factory(),
            owner=owner,
            repo=repo,
            state=state,
            labels=labels,
            limit=limit,
            page=page,
        )

    @mcp.tool()
    @mcp_error_boundary
    async def get_issue_details(
        owner: str = Field(..., description="Repository owner or organization."),
        repo: str = Field(..., description="Repository name."),
        issue_number: int = Field(..., ge=1, description="Issue number (positive integer)."),
    ) -> IssueDetails:
        """Get full details of a GitHub issue: title, body, author, labels, assignees, and state."""
        return await get_issue_details_impl(
            client_factory(),
            owner=owner,
            repo=repo,
            issue_number=issue_number,
        )

    @mcp.tool()
    @mcp_error_boundary
    async def create_issue(
        owner: str = Field(..., description="Repository owner or organization."),
        repo: str = Field(..., description="Repository name."),
        title: str = Field(..., description="Issue title (1-256 characters)."),
        body: str | None = Field(default=None, description="Optional Markdown issue description."),
        labels: Annotated[
            list[str] | None, Field(description="Optional label names.")
        ] = None,
        confirm: bool = Field(
            default=False,
            description="Safety confirmation: must be True to create the issue on GitHub.",
        ),
    ) -> CreatedIssueResult:
        """Create a GitHub issue (requires write mode, token, and confirm=True)."""
        return await create_issue_impl(
            client_factory(),
            settings_factory(),
            owner=owner,
            repo=repo,
            title=title,
            body=body,
            labels=labels,
            confirm=confirm,
        )

    @mcp.tool()
    @mcp_error_boundary
    async def add_issue_comment(
        owner: str = Field(..., description="Repository owner or organization."),
        repo: str = Field(..., description="Repository name."),
        issue_number: int = Field(..., ge=1, description="Target issue number."),
        body: str = Field(..., description="Comment body in Markdown."),
        confirm: bool = Field(
            default=False,
            description="Safety confirmation: must be True to post the comment on GitHub.",
        ),
    ) -> IssueCommentResult:
        """Comment on an issue (requires write mode, token, and confirm=True)."""
        return await add_issue_comment_impl(
            client_factory(),
            settings_factory(),
            owner=owner,
            repo=repo,
            issue_number=issue_number,
            body=body,
            confirm=confirm,
        )
