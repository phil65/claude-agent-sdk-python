Spec versions this SDK targets (Claude Code CLI, TS SDK types, settings schema): see `AGENTS.md`.

# Workflow

```bash
uv sync --all-extras

# Lint and style (versions pinned in the `lint` dependency group)
uv run ruff check . --fix
uv run ruff format .

# Typecheck (only src/, see [tool.ty.src])
uv run ty check

# Unit tests (the default selection, same as CI)
uv run pytest

# Run specific test file
uv run pytest tests/test_client.py

# e2e tests (real Claude CLI + API key): override the marker selection
uv run pytest -m e2e tests/e2e
```

# Codebase Structure

- `src/clawd_code_sdk/` - Main package
  - `client.py` - `ClaudeSDKClient` (sessions, control requests, `one_shot()`), `parse_message`
  - `session.py` - `Session` / `SessionManager` (turn tracking over a client)
  - `mcp_utils.py` - `@tool` and `create_sdk_mcp_server` (in-process MCP servers)
  - `models/` - Pydantic models of the wire protocol (messages, control requests, options,
    hooks, generated `settings.py`)
  - `storage/` - Reading and replaying the CLI's JSONL transcripts (`ARCHITECTURE.md`)
  - `_internal/` - Internal implementation details
    - `query.py` - Control protocol, message reader, bounded message buffer
    - `transport/subprocess_cli.py` - CLI subprocess (on `stdiorpc.StdioChannel`)
    - `transport/subprocess_utils.py` - CLI discovery, options -> CLI flags, environment
    - `sessions.py`, `session_mutations.py` - Listing and editing stored sessions
    - `sdk_mcp_bridge.py`, `mcp_compat.py` - In-process MCP servers over mcp 1.x / 2.x

Hooks: ruff, tombi and ty run on commit, pytest runs on push (pre-push hook; `prek install`
sets up all hook types).
