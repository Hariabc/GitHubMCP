"""Pydantic validation helpers and structured tool output models."""

from __future__ import annotations

import re

from pydantic import BaseModel, Field

from githubmcp.exceptions import ValidationError

# GitHub allows 1-39 alphanumeric chars or single internal hyphens for owners,
# and 1-100 alphanumeric, '.', '_', '-' chars for repositories.
_OWNER_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?$")
_REPO_RE = re.compile(r"^[A-Za-z0-9._-]{1,100}$")
_REF_INVALID_RE = re.compile(r"[\s\x00-\x1f\x7f\\~^:?*\[]")


def validate_repo_ref(owner: str, repo: str) -> tuple[str, str]:
    """Validate and normalize a GitHub ``owner`` and ``repo`` pair."""
    cleaned_owner = owner.strip()
    cleaned_repo = repo.strip()

    if not _OWNER_RE.match(cleaned_owner):
        raise ValidationError(
            "Invalid GitHub owner name. Use 1-39 letters, numbers, or single internal hyphens."
        )

    if (
        not _REPO_RE.match(cleaned_repo)
        or cleaned_repo in {".", ".."}
        or ".." in cleaned_repo
    ):
        raise ValidationError(
            "Invalid GitHub repository name. Use 1-100 valid characters without path traversal."
        )

    return cleaned_owner, cleaned_repo


def validate_repo_file_path(path: str) -> str:
    """Validate a repository-relative file path and block local path traversal."""
    cleaned = path.strip().lstrip("/")
    if not cleaned:
        raise ValidationError("File path cannot be empty.")

    if "\x00" in cleaned or "\\" in cleaned:
        raise ValidationError("File path contains invalid characters.")

    if cleaned.startswith("~") or (len(cleaned) >= 2 and cleaned[1] == ":"):
        raise ValidationError("Absolute or drive-qualified local paths are not allowed.")

    segments = cleaned.split("/")
    if any(seg in {"", ".", ".."} for seg in segments):
        raise ValidationError("File path contains invalid or traversal segments ('..').")

    return "/".join(segments)


def validate_git_ref(ref: str) -> str:
    """Validate a Git branch, tag, or commit reference."""
    cleaned = ref.strip()
    if not cleaned:
        raise ValidationError("Git reference cannot be empty.")
    if (
        cleaned.startswith("-")
        or ".." in cleaned
        or "//" in cleaned
        or _REF_INVALID_RE.search(cleaned)
    ):
        raise ValidationError("Git reference contains invalid characters or sequences.")
    return cleaned


# --- Repository Models ---


class RepositorySummary(BaseModel):
    full_name: str
    owner: str
    name: str
    description: str | None = None
    language: str | None = None
    stars: int = 0
    forks: int = 0
    url: str


class SearchRepositoriesResult(BaseModel):
    query: str
    total_count: int
    returned_count: int
    repositories: list[RepositorySummary]


class RepositoryInfo(BaseModel):
    name: str
    owner: str
    full_name: str
    description: str | None = None
    stars: int = 0
    forks: int = 0
    open_issues: int = 0
    language: str | None = None
    default_branch: str
    is_private: bool
    url: str


class BranchInfo(BaseModel):
    name: str
    commit_sha: str
    protected: bool = False


class BranchListResult(BaseModel):
    repository: str
    page: int
    returned_count: int
    branches: list[BranchInfo]


# --- Commit Models ---


class CommitSummary(BaseModel):
    sha: str
    message: str
    author: str | None = None
    date: str | None = None
    url: str


class CommitListResult(BaseModel):
    repository: str
    branch: str | None = None
    returned_count: int
    commits: list[CommitSummary]


class ChangedFile(BaseModel):
    filename: str
    status: str
    additions: int = 0
    deletions: int = 0
    changes: int = 0


class CommitDetails(BaseModel):
    repository: str
    sha: str
    message: str
    author: str | None = None
    author_email: str | None = None
    date: str | None = None
    additions: int = 0
    deletions: int = 0
    total_changes: int = 0
    files_changed_count: int = 0
    files: list[ChangedFile] = Field(default_factory=list)
    url: str


# --- File Models ---


class FileContentsResult(BaseModel):
    repository: str
    path: str
    ref: str | None = None
    size_bytes: int
    encoding: str
    sha: str
    content: str
    url: str


# --- Issue Models ---


class IssueSummary(BaseModel):
    number: int
    title: str
    state: str
    author: str | None = None
    labels: list[str] = Field(default_factory=list)
    comments_count: int = 0
    created_at: str
    url: str


class IssueListResult(BaseModel):
    repository: str
    state: str
    page: int
    returned_count: int
    issues: list[IssueSummary]


class IssueDetails(BaseModel):
    repository: str
    number: int
    title: str
    description: str | None = None
    author: str | None = None
    labels: list[str] = Field(default_factory=list)
    assignees: list[str] = Field(default_factory=list)
    status: str
    comments_count: int = 0
    created_at: str
    updated_at: str
    url: str


class CreatedIssueResult(BaseModel):
    repository: str
    number: int
    title: str
    state: str
    url: str


class IssueCommentResult(BaseModel):
    repository: str
    issue_number: int
    comment_id: int
    author: str | None = None
    body: str
    url: str


# --- Pull Request Models ---


class PullRequestSummary(BaseModel):
    number: int
    title: str
    state: str
    author: str | None = None
    source_branch: str
    target_branch: str
    draft: bool = False
    created_at: str
    url: str


class PullRequestListResult(BaseModel):
    repository: str
    state: str
    page: int
    returned_count: int
    pull_requests: list[PullRequestSummary]


class PullRequestDetails(BaseModel):
    repository: str
    number: int
    title: str
    description: str | None = None
    author: str | None = None
    source_branch: str
    target_branch: str
    status: str
    draft: bool = False
    merged: bool = False
    mergeable: bool | None = None
    merge_commit_sha: str | None = None
    merged_by: str | None = None
    merged_at: str | None = None
    commits_count: int = 0
    additions: int = 0
    deletions: int = 0
    changed_files: int = 0
    url: str
