"""Reusable MCP prompt templates for repository workflows."""

from __future__ import annotations

from mcp.server import MCPServer


def register_prompts(mcp: MCPServer) -> None:
    """Register workflow prompts on the MCP server (no external LLM calls)."""

    @mcp.prompt(
        name="repository_overview",
        title="Repository Overview",
        description=(
            "Prepare a structured architectural and health summary for a GitHub repository."
        ),
    )
    def repository_overview_prompt(owner: str, repo: str) -> str:
        return (
            f"Analyze the GitHub repository `{owner}/{repo}` using the GitHubMCP tools and "
            "resources:\n"
            f"1. Call `get_repository_info` (or read `github://repo/{owner}/{repo}/overview`) "
            "for core metadata.\n"
            f"2. Read the README via `github://repo/{owner}/{repo}/readme` or "
            "`get_file_contents`.\n"
            "3. Call `list_branches` and `list_commits` (limit 10) to inspect recent activity.\n"
            "4. Call `list_issues` (state='open') and `list_pull_requests` (state='open') to "
            "check active work.\n\n"
            "Summarize: purpose, primary tech stack, activity level, open maintenance load, "
            "and key entry-point files."
        )

    @mcp.prompt(
        name="pr_review_preparation",
        title="Pull Request Review Preparation",
        description="Gather context and checklist items before reviewing a GitHub pull request.",
    )
    def pr_review_preparation_prompt(owner: str, repo: str, pull_number: int) -> str:
        return (
            f"Prepare a thorough review brief for pull request #{pull_number} in "
            f"`{owner}/{repo}`:\n"
            f"1. Call `get_pull_request_details` for `owner='{owner}'`, `repo='{repo}'`, "
            f"`pull_number={pull_number}`.\n"
            "2. Call `list_commits` on the PR's `source_branch` to inspect the commit history.\n"
            "3. Read modified or core files via `get_file_contents` if referenced in the PR "
            "description.\n"
            "4. Check related open issues with `list_issues` if the PR fixes an issue.\n\n"
            "Produce: (a) change summary, (b) branch & merge readiness status, "
            "(c) potential risk areas or missing tests, and (d) constructive review questions."
        )

    @mcp.prompt(
        name="issue_investigation",
        title="Issue Investigation",
        description=(
            "Investigate a GitHub issue by correlating its report with recent commits and code."
        ),
    )
    def issue_investigation_prompt(owner: str, repo: str, issue_number: int) -> str:
        return (
            f"Investigate issue #{issue_number} in `{owner}/{repo}`:\n"
            f"1. Call `get_issue_details` for `owner='{owner}'`, `repo='{repo}'`, "
            f"`issue_number={issue_number}`.\n"
            "2. Call `list_commits` (limit 15) and inspect relevant commits with "
            "`get_commit_details` to see if recent changes relate to the issue.\n"
            "3. Read any files or modules mentioned in the issue using `get_file_contents`.\n\n"
            "Summarize: reproduction context, likely affected modules, related commits, and a "
            "recommended next action."
        )
