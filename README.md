# GitHubMCP — GitHub Repository Management MCP Server

A production-quality, beginner-friendly **Model Context Protocol (MCP)** server written in Python using the official MCP Python SDK (`mcp` v2 `MCPServer`), `httpx`, and `Pydantic`. It lets MCP-compatible AI clients (such as Claude Desktop, Cursor, or MCP Inspector) search, inspect, and safely interact with GitHub repositories without requiring any paid LLM API keys or external databases.

---

## 1. Project Overview

**GitHubMCP** exposes **12 structured MCP tools**, **4 MCP resources/templates**, and **3 MCP workflow prompts** backed by the official GitHub REST API v3. It supports both:
- **Local Mode (`STDIO`)** for desktop clients like Claude Desktop and local debugging with MCP Inspector.
- **Hosted Mode (`Streamable HTTP`)** for remote deployment on Render's free web service tier, complete with a `/health` endpoint and DNS-rebinding protection.

---

## 2. Problem Statement

AI assistants frequently need accurate, live repository context (metadata, branches, recent commits, file contents, issues, and pull requests) without scraping web pages or risking destructive repository changes. **GitHubMCP** solves this by providing a typed, read-only-by-default MCP interface with strict input validation, rate-limit handling, bounded retries, secret redaction, and explicit write safeguards.

---

## 3. MCP Architecture

```mermaid
flowchart LR
    subgraph Clients["MCP Clients (Hosts)"]
        CD["Claude Desktop / IDE<br/>(STDIO)"]
        INS["MCP Inspector<br/>(STDIO or HTTP)"]
        REM["Remote MCP Client<br/>(Streamable HTTP)"]
    end

    subgraph Server["GitHubMCP (mcp.server.MCPServer)"]
        TR["Transports<br/>STDIO | Streamable HTTP (/mcp) + GET /health"]
        SEC["Validation & Security<br/>Pydantic, Read-Only Guard, Audit & Token Redaction"]
        CAP["MCP Capabilities<br/>12 Tools | Resources | Prompts"]
        GH["GitHubClient (Async HTTPX)<br/>Timeouts, Bounded Retries, Rate-Limit Handling"]
    end

    API["GitHub REST API v3<br/>(api.github.com)"]

    CD <-->|"JSON-RPC over stdin/stdout"| TR
    INS <-->|"STDIO or HTTP"| TR
    REM <-->|"JSON-RPC over HTTP POST/SSE"| TR
    TR --> SEC --> CAP --> GH
    GH <-->|"HTTPS + Optional Fine-Grained PAT"| API
```

- **No LLM inside the server:** The MCP client's LLM decides *which* tools/resources to invoke during `tools/list` and `tools/call`. GitHubMCP stays 100% independent of OpenAI, Anthropic, Groq, or Gemini API keys.
- **Transports:**
  - `stdio`: JSON-RPC over `stdin`/`stdout` (all logs routed to `stderr` so frames are never corrupted).
  - `streamable-http`: Stateless ASGI app served via Uvicorn at `/mcp` plus `GET /health`.

---

## 4. Technologies Used

| Component | Technology |
|---|---|
| Language | Python 3.11+ |
| MCP SDK | Official `mcp` Python SDK (`v2.x`, `MCPServer`) |
| GitHub Integration | GitHub REST API v3 |
| HTTP Client | `httpx` (async) |
| Validation & Config | `pydantic`, `python-dotenv` |
| Code Quality | `ruff` |
| MCP UI Client | MCP Inspector (`@modelcontextprotocol/inspector`) |
| Hosting | Render Free Web Service |

---

## 5. Feature List

### 12 MCP Tools
- **Repositories:** `search_repositories`, `get_repository_info`, `list_branches`
- **Commits:** `list_commits`, `get_commit_details`
- **Files:** `get_file_contents` (blocks path traversal, directories, binaries, and >1 MB files)
- **Issues:** `list_issues` (filters out PRs), `get_issue_details`, `create_issue` (write-guarded), `add_issue_comment` (write-guarded)
- **Pull Requests:** `list_pull_requests`, `get_pull_request_details`

### MCP Resources
- `github://server/info` — Server version, transport, and read-only/read-write mode
- `github://repo/{owner}/{repo}/overview` — Repository metadata JSON
- `github://repo/{owner}/{repo}/readme` — Decoded README Markdown
- `github://repo/{owner}/{repo}/commits` — Latest 10 commits JSON

### MCP Prompts
- `repository_overview` — Guided repository health & architecture inspection
- `pr_review_preparation` — Structured pull request review checklist
- `issue_investigation` — Root-cause investigation workflow across issue, commits, and files

---

## 6. Project Directory Structure

```text
GitHubMCP/
├── .agents/mcp_config.json
├── .vscode/mcp.json        # (local VS Code config; gitignored)
├── src/githubmcp/
│   ├── __init__.py
│   ├── auth.py
│   ├── config.py
│   ├── exceptions.py
│   ├── github_client.py
│   ├── logging_config.py
│   ├── models.py
│   ├── prompts.py
│   ├── resources.py
│   ├── server.py
│   └── tools/
│       ├── __init__.py
│       ├── commits.py
│       ├── files.py
│       ├── issues.py
│       ├── pull_requests.py
│       └── repositories.py
├── .env.example
├── .gitignore
├── LICENSE
├── pyproject.toml
├── README.md
├── render.yaml
└── requirements.txt
```

---

## 7. Local Installation Instructions (Windows PowerShell)

```powershell
# 1. Clone the repository and enter the directory
git clone <your-repo-url> GitHubMCP
cd GitHubMCP

# 2. Create and activate a Python 3.11+ virtual environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 3. Install dependencies and editable package
python -m pip install --upgrade pip
pip install -e .
```

---

## 8. Environment Variable Setup

Copy `.env.example` to `.env`:

```powershell
Copy-Item .env.example .env
```

Key variables:
- `GITHUB_TOKEN`: Optional for public read-only requests; required for higher rate limits, private repos, or write tools.
- `GITHUBMCP_ALLOW_WRITE`: Defaults to `false` (strict read-only mode). Set `true` only when you intentionally want `create_issue` and `add_issue_comment` enabled.
- `MCP_TRANSPORT`: `stdio` (default) or `streamable-http`.
- `HOST` / `PORT`: Bind interface and port for HTTP mode (`127.0.0.1` / `8000` locally, `0.0.0.0` / `$PORT` on Render).
- `ALLOWED_HOSTS`: Optional comma-separated hostnames allowed by DNS-rebinding middleware (`RENDER_EXTERNAL_HOSTNAME` is automatically trusted).
- `LOG_LEVEL`: `INFO` (default), `DEBUG`, `WARNING`, `ERROR`.

---

## 9. GitHub Token Creation Instructions

For least-privilege security, use a **Fine-Grained Personal Access Token**:
1. Open GitHub → **Settings → Developer settings → Personal access tokens → Fine-grained tokens → Generate new token**.
2. Restrict **Repository access** to only the repositories you need.
3. Grant **Repository permissions**:
   - Read-only usage: **Metadata (Read-only)** + **Contents (Read-only)** + **Issues (Read-only)** + **Pull requests (Read-only)**.
   - If enabling write tools (`GITHUBMCP_ALLOW_WRITE=true`): elevate **Issues** to **Read and write**.
4. Copy the token into `.env` as `GITHUB_TOKEN=github_pat_...` (never commit `.env`).

---

## 10. Local MCP Server Execution

```powershell
# Run over STDIO (default)
.\.venv\Scripts\python.exe -m githubmcp.server

# Or run locally over Streamable HTTP for testing
.\.venv\Scripts\python.exe -m githubmcp.server --transport streamable-http --host 127.0.0.1 --port 8000
```

---

## 11. MCP Client Configuration Examples (Antigravity, VS Code, Cursor, Windsurf, Cline, Claude)

### Google Antigravity (`.agents/mcp_config.json` or `~/.gemini/config/mcp_config.json`)
- **Antigravity App:** Open **Plugins** (or **Customizations**) in the left sidebar → **Installed** → **MCP Servers**.
- **Antigravity IDE:** Click **`…` → MCP Servers → Manage MCP Servers → View raw config**.

Workspace config (`.agents/mcp_config.json`):

```json
{
  "mcpServers": {
    "githubmcp": {
      "command": "C:\\Users\\vorug\\OneDrive\\Desktop\\GitHubMCP\\.venv\\Scripts\\python.exe",
      "args": ["-m", "githubmcp.server"],
      "env": {
        "GITHUBMCP_ALLOW_WRITE": "false"
      }
    }
  }
}
```
*(For hosted/local Streamable HTTP in Antigravity, use `"serverUrl": "http://127.0.0.1:8000/mcp"` instead of `command`/`args`.)*

### VS Code (`.vscode/mcp.json`)
```json
{
  "servers": {
    "githubmcp": {
      "type": "stdio",
      "command": "${workspaceFolder}\\.venv\\Scripts\\python.exe",
      "args": ["-m", "githubmcp.server"],
      "env": {
        "GITHUBMCP_ALLOW_WRITE": "false"
      }
    }
  }
}
```
*(Or use `"type": "http"` with `"url": "http://127.0.0.1:8000/mcp"` when running Streamable HTTP mode.)*

### Cursor (`.cursor/mcp.json`), Windsurf (`mcp_config.json`), & Cline (`cline_mcp_settings.json`)
```json
{
  "mcpServers": {
    "githubmcp": {
      "command": "C:\\Users\\vorug\\OneDrive\\Desktop\\GitHubMCP\\.venv\\Scripts\\python.exe",
      "args": ["-m", "githubmcp.server"],
      "env": {
        "GITHUB_TOKEN": "github_pat_your_token_here",
        "GITHUBMCP_ALLOW_WRITE": "false"
      }
    }
  }
}
```

### Claude Desktop (`%APPDATA%\Claude\claude_desktop_config.json`)
Use the same `"mcpServers"` JSON block above and restart Claude Desktop after saving.

---

## 12. MCP Inspector Connection Instructions

Requires Node.js LTS (`>= 22` for `@modelcontextprotocol/inspector@2.x`):

```powershell
npx @modelcontextprotocol/inspector
```

1. Open the Inspector URL printed in your terminal.
2. Click **Add Servers → + Add manually**.
3. Choose **Streamable HTTP** (`http://127.0.0.1:8000/mcp` while running HTTP mode) or **STDIO** (`.\.venv\Scripts\python.exe` with args `-m githubmcp.server`).
4. Toggle the server to **Connected**, then browse **Tools**, **Resources**, and **Prompts**.

---

## 13. Free Hosting Deployment Instructions (Render)

1. Push this repository to GitHub (`.env` is gitignored).
2. In Render, click **New + → Blueprint** (uses [render.yaml](render.yaml)) or **New + → Web Service** connected to your repo:
   - **Runtime:** Python 3
   - **Plan:** Free
   - **Build Command:** `pip install --upgrade pip && pip install -r requirements.txt && pip install . --no-deps --no-build-isolation`
   - **Start Command:** `githubmcp --transport streamable-http --host 0.0.0.0 --port $PORT`
   - **Health Check Path:** `/health`
3. Add environment variables in the Render dashboard (`GITHUB_TOKEN` optional/secret, `GITHUBMCP_ALLOW_WRITE=false`).
4. Deploy and verify `https://<your-service>.onrender.com/health` returns `{"status": "ok", ...}`.

---

## 14. Hosted MCP Client Connection Instructions

- **Live Deployment:** `https://githubmcp-m4h1.onrender.com`
- **Hosted MCP Endpoint:** `https://githubmcp-m4h1.onrender.com/mcp`
- **Health Check Endpoint:** `https://githubmcp-m4h1.onrender.com/health`
- **Transport:** `Streamable HTTP` (`stateless_http=True`, `json_response=True`)

### Use Hosted Server in Any VS Code Project (`.vscode/mcp.json`)
```json
{
  "servers": {
    "githubmcp": {
      "type": "http",
      "url": "https://githubmcp-m4h1.onrender.com/mcp"
    }
  }
}
```

### Use Hosted Server in Google Antigravity (`mcp_config.json`)
```json
{
  "mcpServers": {
    "githubmcp-hosted": {
      "serverUrl": "https://githubmcp-m4h1.onrender.com/mcp"
    }
  }
}
```

### Use Hosted Server in Cursor (`.cursor/mcp.json`)
```json
{
  "mcpServers": {
    "githubmcp": {
      "url": "https://githubmcp-m4h1.onrender.com/mcp"
    }
  }
}
```

### Use Programmatically in Python
```python
import asyncio
from mcp import Client


async def main() -> None:
    async with Client("https://githubmcp-m4h1.onrender.com/mcp") as client:
        tools = await client.list_tools()
        print([t.name for t in tools.tools])
        res = await client.call_tool(
            "get_repository_info", {"owner": "octocat", "repo": "Hello-World"}
        )
        print(res.content[0].text)


asyncio.run(main())
```

You can also connect **MCP Inspector** by selecting **Streamable HTTP** and entering `https://githubmcp-m4h1.onrender.com/mcp`.

---

## 15. Example Tool Calls

- **Search Python MCP repos:** `search_repositories(query="mcp", language="python", sort="stars", limit=5)`
- **Repository info:** `get_repository_info(owner="modelcontextprotocol", repo="python-sdk")`
- **Latest commits:** `list_commits(owner="octocat", repo="Hello-World", limit=5)`
- **Read README:** `get_file_contents(owner="octocat", repo="Hello-World", path="README")`
- **Open issues:** `list_issues(owner="octocat", repo="Hello-World", state="open")`
- **Create issue (write-enabled only):** `create_issue(owner="...", repo="...", title="Improve API documentation", confirm=True)`

---

## 16. Security Considerations

- **Read-only by default:** Write tools fail closed unless `GITHUBMCP_ALLOW_WRITE=true`, `GITHUB_TOKEN` is set, and `confirm=True` is supplied.
- **No destructive operations:** Deleting repositories, branches, or issues is intentionally excluded.
- **Secret protection:** Tokens are stored in Pydantic `SecretStr`, never hardcoded, and stripped from logs by `SecretRedactingFilter`.
- **Path & parameter validation:** Rejects `..` traversal, drive-qualified paths, backslashes, and malformed repository slugs before making HTTP calls.
- **DNS-rebinding protection:** `TransportSecuritySettings` restricts allowed `Host` headers in Streamable HTTP mode.

---

## 17. Limitations & Future Improvements

- **Render Free Tier Sleep:** Free instances spin down after 15 minutes of inactivity (~50s+ cold start on the next request), have 512 MB RAM / 0.1 CPU, and wipe ephemeral local storage on restart.
- **1 MB Inline File Limit:** GitHub's Contents API limits `get_file_contents` to 1 MB UTF-8 files.
- **Unauthenticated Rate Limits:** Without `GITHUB_TOKEN`, GitHub limits public API calls to 60 requests/hour per IP (shared on hosted platforms).
- **Future Improvements:** Add optional OAuth/bearer auth middleware for hosted multi-user access, commit diff patching, and PR review comment support.
