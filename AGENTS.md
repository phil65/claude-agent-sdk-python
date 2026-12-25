# AGENTS.md

Python SDK for the Claude Code CLI (fork of `claude-agent-sdk-python`).

## Workflow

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

## Codebase structure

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

## Strict message parsing

Set `CLAWD_STRICT_MESSAGES=1` in development and CI: an unknown CLI message type then raises
`MessageParseError` instead of being skipped with a warning (the default for users). The test
suite sets it in `tests/conftest.py`. An error from it after a CLI update means a new message type
to model in `models/`. The same goes for CLI-to-SDK control requests (`IncomingControlRequest`):
one that fails validation is always answered with an error response (the reader keeps going) and,
under the variable, also raises `MessageParseError` in the message stream.

## Tests and CI

CI (`.github/workflows/build.yml`, from the copier-phil65 template) runs unit tests only:
`addopts` in `pyproject.toml` deselects `slow`, `acp_snapshot`, `e2e` and `integration`, so a
plain `uv run pytest` locally runs the same selection. Integration and e2e tests need a real
Claude CLI and/or an API key and run locally on demand (`uv run pytest -m e2e tests/e2e`).
Everything under `tests/e2e/` is marked `e2e` automatically (`tests/conftest.py`). A new test that
starts the real CLI or calls the network gets `@pytest.mark.integration` or `@pytest.mark.e2e`;
unit tests that construct `SubprocessCLITransport` pass a dummy `cli_path` instead of relying on
CLI discovery. Releases: tag `vX.Y.Z`, the tag's Build run publishes via PyPI Trusted Publishing.

## Specs

| Spec | URL | Targets | Code | Update check |
|---|---|---|---|---|
| Claude Code CLI (stream-json / control protocol) | https://code.claude.com/docs/en/cli-reference | CLI 2.1.357 (`__cli_version__` in `src/clawd_code_sdk/__init__.py`) | `src/clawd_code_sdk/_internal/transport/`, `src/clawd_code_sdk/_internal/query.py`, `parse_message` in `src/clawd_code_sdk/client.py` | https://github.com/anthropics/claude-code/blob/main/CHANGELOG.md; bump with `python scripts/update_cli_version.py <version>` |
| Claude Agent SDK TypeScript types (reference for the models) | https://www.npmjs.com/package/@anthropic-ai/claude-agent-sdk | `@anthropic-ai/claude-agent-sdk` 0.3.357 (`reference/VERSION.json`; npm dist-tags `latest` and `next` when synced) | `reference/sdk.d.ts`, `reference/sdk-tools.d.ts`, `src/clawd_code_sdk/models/` | `python scripts/update_sdk_reference.py`, then `python scripts/diff_sdk_reference.py --git-rev HEAD` |
| Claude Code settings JSON schema | https://json.schemastore.org/claude-code-settings.json | SchemaStore revision `5e3e906` (2026-11-28), checked unchanged 2026-12-23 | `src/clawd_code_sdk/models/settings.py` (generated with [oxmodel](https://github.com/phil65/oxmodel) by `scripts/generate_settings_models.py`) | `python scripts/generate_settings_models.py` and diff; https://code.claude.com/docs/en/settings |
| Upstream Python SDK (`claude-agent-sdk-python`, reviewed for fixes, not merged) | https://github.com/anthropics/claude-agent-sdk-python | last reviewed `469aea8` (2026-12-23, after upstream v0.2.193); fork point `05d2eb4` (2026-01-17) | whole package (`_internal/transport/`, `_internal/query.py`, `models/`) | `scripts/upstream_since.sh`, see "Upstream sync" below |

## Upstream sync

The fork no longer merges upstream (last merge: `05d2eb4`, 2026-01-17). Instead, upstream commits
are reviewed and relevant fixes are ported by hand. The Claude Code CLI and the TypeScript SDK types
are the primary sources for the protocol (rows above); upstream Python is a source of bug fixes.

Review, about monthly or before a minor release:

1. `scripts/upstream_since.sh` lists upstream commits touching `src/` since the recorded sha
   (oldest first, CLI bumps and releases left out).
2. Classify each: bug fix / protocol or message type / feature / docs, CI, tests only. Check by
   reading our code, not by hashes: much is restructured (pydantic models, asyncio instead of
   anyio/trio, stdin always open, skills and agents in the initialize request).
3. Port clear bug fixes and protocol additions with tests, one small commit each, with
   `Upstream: <sha>` in the message. Features and design differences go to the owner.
4. Record the newest reviewed upstream sha and date in the table above (`last reviewed`).

Protocol updates (independent of upstream Python): `python scripts/update_sdk_reference.py`
(diff in `reference/CHANGES.md`), port the delta to `models/`, then
`python scripts/update_cli_version.py <version>` with the matching CLI version, and check the
CLI changelog for SDK-relevant entries. Update both rows above.

Deliberately not taken from upstream (as of `469aea8`): trio support, `SessionStore` mirroring (and its `--continue` fix 6a1d71e,
the credential-store fix c80cb8b),
`client_app` label derivation, `--system-prompt-file`.

Open, owner's decision (as of `469aea8`): merging the `sandbox` option into the `sandbox` block
of `settings` key by key instead of replacing it (8411d8e, 18ae38e on top of it: `denyRead` over
`allowRead`, relative paths and protection of the settings file).

Taken, but differently: `wait_for_background_agents` (cbb3dae) is what `receive_response()` always
does here, as it reads until `idle` and not to the first result; only its warning when closing stops
a working CLI was ported. Unknown message types are skipped only in the client's receive loop
(`parse_message` stays strict) and raise under `CLAWD_STRICT_MESSAGES`. The CLI version check reads
`claude_code_version` from the initialize response (falling back to the first `system/init`
message). Fine-grained tool streaming (upstream reverted its default: it can 400 on proxies and
Bedrock/Vertex 4.5 models) is `fine_grained_tool_streaming="auto"`: on for Anthropic's first-party
API only, decided like the CLI's provider selection (`uses_first_party_api` in
`subprocess_utils.py`). The `can_use_tool` shadowing warning (#1081) names `on_permission`.
`--await-initialize` on resumed launches (57b4e4b) goes to every CLI, not only a bundled one
(`reads_initialize_at_launch` in `models/options.py`; minimum Claude Code 2.1.327 in
`MINIMUM_CLAUDE_CODE_VERSION` for default `settings_delivery="initialize"`, 2.1.261 for
`--await-initialize`); its second part (keep stdin open after an empty prompt stream
while the CLI reruns a deferred call) has no counterpart: stdin stays open until `disconnect()`.
The client takes `session_state` from the initialize answer instead.
