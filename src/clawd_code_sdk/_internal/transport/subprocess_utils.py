"""Subprocess transport implementation using Claude Code CLI."""

import functools
import logging
import os
from pathlib import Path
import platform
import re
import shutil
from typing import TYPE_CHECKING, Literal, assert_never
from urllib.parse import urlsplit

import anyenv
from stdiorpc import is_windows_batch_path

from clawd_code_sdk._errors import (
    CLIConnectionError,
    CLINotFoundError,
)
from clawd_code_sdk.models import (
    ContinueLatest,
    FromPR,
    NewSession,
    ResumeSession,
    SdkPluginConfig,
    ThinkingConfigAdaptive,
    ThinkingConfigDisabled,
    ThinkingConfigEnabled,
)


if TYPE_CHECKING:
    from collections.abc import Mapping

    from clawd_code_sdk.models import ClaudeAgentOptions


logger = logging.getLogger(__name__)

MINIMUM_CLAUDE_CODE_VERSION = "2.1.261"
"""Oldest supported CLI: ``--await-initialize``, passed on every resume, needs it."""


def check_claude_version(version: str | None) -> None:
    """Warn if the CLI version (from the initialize response or init message) is too old.

    Warning-only: a missing or unparsable version is logged, not raised.
    Skipped when ``CLAUDE_AGENT_SDK_SKIP_VERSION_CHECK`` is set.
    """
    if os.environ.get("CLAUDE_AGENT_SDK_SKIP_VERSION_CHECK"):
        return
    if not version or not (match := re.match(r"(\d+)\.(\d+)\.(\d+)", version)):
        logger.warning("Could not determine the Claude Code version (got %r)", version)
        return
    minimum = tuple(int(x) for x in MINIMUM_CLAUDE_CODE_VERSION.split("."))
    if tuple(int(x) for x in match.groups()) < minimum:
        logger.warning(
            "Claude Code version %s is unsupported by this SDK (minimum %s). "
            "Some features may not work correctly.",
            version,
            MINIMUM_CLAUDE_CODE_VERSION,
        )


@functools.cache
def find_bundled_cli() -> str | None:
    """Find bundled CLI binary if it exists."""
    # Determine the CLI binary name based on platform
    cli_name = "claude.exe" if platform.system() == "Windows" else "claude"
    # Get the path to the bundled CLI
    # The _bundled directory is in the same package as this module
    bundled_path = Path(__file__).parent.parent.parent / "_bundled" / cli_name
    if bundled_path.exists() and bundled_path.is_file():
        logger.info("Using bundled Claude Code CLI: %s", bundled_path)
        return str(bundled_path)
    return None


@functools.cache
def find_cli() -> str:
    """Find Claude Code CLI binary."""
    # First, check for bundled CLI
    if bundled_cli := find_bundled_cli():
        return bundled_cli

    # Fall back to system-wide search
    home_path = Path.home()
    if platform.system() == "Windows":
        # Only a native claude.exe (upstream #1484): CreateProcess can't run an
        # extensionless wrapper script, and npm's claude.cmd shim is refused (see
        # reject_windows_batch_cli). And only in absolute PATH entries:
        # shutil.which() would search the working directory first.
        for directory in map(Path, os.environ.get("PATH", "").split(os.pathsep)):
            exe = directory / "claude.exe"
            if directory.is_absolute() and os.path.isfile(exe):  # noqa: PTH113
                return str(exe)
        locations = [home_path / ".local/bin/claude.exe"]
    elif cli := shutil.which("claude"):
        return cli
    else:
        locations = [
            home_path / ".npm-global/bin/claude",
            Path("/usr/local/bin/claude"),
            home_path / ".local/bin/claude",
            home_path / "node_modules/.bin/claude",
            home_path / ".yarn/bin/claude",
            home_path / ".claude/local/claude",
        ]
    for path in locations:
        if path.exists() and path.is_file():
            return str(path)

    raise CLINotFoundError(
        "Claude Code not found. Install with:\n"
        "  npm install -g @anthropic-ai/claude-code\n"
        "\nIf already installed locally, try:\n"
        '  export PATH="$HOME/node_modules/.bin:$PATH"\n'
        "\nOr provide the path via ClaudeAgentOptions:\n"
        "  ClaudeAgentOptions(cli_path='/path/to/claude')"
    )


def is_windows_batch_cli(cli_path: str) -> bool:
    """Whether ``cli_path`` names a .bat/.cmd batch script on Windows (always False elsewhere)."""
    return platform.system() == "Windows" and is_windows_batch_path(cli_path)


def reject_windows_batch_cli(cli_path: str) -> None:
    """Refuse to run a .bat/.cmd script as the CLI on Windows (upstream #1127).

    CreateProcess runs batch scripts through ``cmd.exe /c``, which re-parses the
    whole command line. ``subprocess.list2cmdline`` only quotes for the MSVCRT
    argv rules, so cmd.exe metacharacters in an argument (a session title, the
    MCP config JSON, a system prompt) could run injected commands. There is no
    reliable escaping for cmd.exe ("BatBadBut", CVE-2024-27980), so refuse.

    Raises:
        CLIConnectionError: If ``cli_path`` is a batch script on Windows.
    """
    if not is_windows_batch_cli(cli_path):
        return
    raise CLIConnectionError(
        f"Refusing to execute batch script {cli_path!r}: Windows runs .bat/.cmd files "
        "via cmd.exe, which can execute commands injected through CLI arguments. "
        "Use a native claude.exe instead: install Claude Code natively "
        "(irm https://claude.ai/install.ps1 | iex) or point "
        "ClaudeAgentOptions(cli_path=...) at a claude.exe."
    )


def to_cli_args(options: ClaudeAgentOptions) -> list[str]:
    """Build the CLI flags for the options.

    Option values go out attached to their flag as one ``--flag=value`` argument, as the
    TypeScript SDK sends them, so a value starting with dashes (a model name, a path) is
    never read as a flag of its own (upstream #1501). Not attached: ``--settings`` and
    ``--mcp-config`` (two arguments as in the TypeScript SDK; a dash-leading path is
    attached or prefixed) and ``extra_args`` without a dash-leading value (the flag may
    take no value, and the CLI rejects ``--flag=value`` for those).
    """
    cmd: list[str] = []
    match options.tools:
        case []:
            cmd.append("--tools=")
        case list() as tools:
            cmd.append(f"--tools={','.join(tools)}")
        case {"type": "preset"}:
            cmd.append("--tools=default")

    if options.allowed_tools is not None:
        cmd.append(f"--allowedTools={','.join(options.allowed_tools)}")

    if options.max_turns:
        cmd.append(f"--max-turns={options.max_turns}")

    if options.max_budget_usd is not None:
        cmd.append(f"--max-budget-usd={options.max_budget_usd}")

    if options.task_budget is not None:
        cmd.append(f"--task-budget={options.task_budget}")

    if options.disallowed_tools:
        cmd.append(f"--disallowedTools={','.join(options.disallowed_tools)}")

    if options.model:
        cmd.append(f"--model={options.model}")

    if options.fallback_model:
        cmd.append(f"--fallback-model={options.fallback_model}")

    if options.context_1m:
        cmd.append("--betas=context-1m-2025-08-07")

    if isinstance(options.on_permission, str):
        cmd.append(f"--permission-prompt-tool={options.on_permission}")

    if options.permission_mode:
        cmd.append(f"--permission-mode={options.permission_mode}")

    if options.permission_prompts:
        cmd.append(f"--permission-prompts={options.permission_prompts}")

    if options.project_config_root is not None:
        cmd.append(f"--project-config-root={options.project_config_root}")

    session = options.get_session()
    match session:
        case NewSession(session_id=str() as sid):
            cmd.append(f"--session-id={sid}")
        case NewSession():
            pass
        case ResumeSession(session_id=sid, fork=fork, at_message=at_msg):
            # Equals form: --resume takes an optional value, so a separate token
            # starting with "-" would be parsed as a flag (upstream #1123).
            cmd.append(f"--resume={sid}")
            if fork:
                cmd.append("--fork-session")
            if at_msg is not None:
                cmd.append(f"--resume-session-at={at_msg}")
            if session.drops_turn is not None:
                cmd.append(f"--resume-drops-turn={session.drops_turn}")
        case ContinueLatest(fork=fork):
            cmd.append("--continue")
            if fork:
                cmd.append("--fork-session")
        case FromPR(pr=pr, fork=fork):
            cmd.append(f"--from-pr={pr}")
            if fork:
                cmd.append("--fork-session")
        case _ as unreachable:
            assert_never(unreachable)

    if not session.persist:
        cmd.append("--no-session-persistence")

    # Handle settings and sandbox: merge sandbox into settings if both are provided
    if settings_value := options.build_settings_value():
        # Two arguments (as the TypeScript SDK sends it). A value starting with "-"
        # can only be a file path: "./" keeps the file and stops it reading as a flag.
        if settings_value.startswith("-"):
            settings_value = f"./{settings_value}"
        cmd.extend(["--settings", settings_value])

    if options.add_dirs:
        cmd.extend(f"--add-dir={directory}" for directory in options.add_dirs)

    match options.mcp_servers:
        case dict():
            if servers_for_cli := options.argv_mcp_servers():
                dct = anyenv.dump_json({"mcpServers": servers_for_cli})
                cmd.extend(["--mcp-config", dct])

        case str() | Path() as path if str(path).startswith("-"):
            cmd.append(f"--mcp-config={path}")
        case str() | Path() as path if str(path):
            cmd.extend(["--mcp-config", str(path)])

    if options.agent:
        cmd.append(f"--agent={options.agent}")

    if options.allow_dangerously_skip_permissions:
        # Allows switching to bypassPermissions; --dangerously-skip-permissions would start in it
        cmd.append("--allow-dangerously-skip-permissions")

    if options.debug_file:
        cmd.append(f"--debug-file={options.debug_file}")

    if options.strict_mcp_config:
        cmd.append("--strict-mcp-config")

    if options.include_hook_events:
        cmd.append("--include-hook-events")

    if options.replay_user_messages:
        cmd.append("--replay-user-messages")

    match options.worktree:
        case True:
            cmd.append("--worktree")
        case str():
            cmd.append(f"--worktree={options.worktree}")

    if options.chrome:
        cmd.append("--chrome")

    if options.setting_sources is not None:
        # One token, so that [] reaches the CLI as an empty list (no filesystem
        # settings) instead of being dropped (CLI defaults) (upstream #822).
        cmd.append(f"--setting-sources={','.join(options.setting_sources)}")

    if awaits_initialize := options.reads_initialize_at_launch():
        # The CLI reads the initialize request first: on a resume (hooks for a deferred tool
        # call it reruns) and for MCP servers, plugins and settings sent in it
        cmd.append("--await-initialize")
    if options.initialize_settings() is not None:
        # Settings in the initialize request are read only when announced up front
        cmd.append("--initialize-fields=settings")

    # Add plugin directories (unless they go in the initialize request)
    for plugin in options.plugins if options.initialize_plugins() is None else ():
        match plugin:
            case SdkPluginConfig(skip_mcp_discovery=True):
                cmd.append(f"--plugin-dir-no-mcp={plugin.path}")
            case SdkPluginConfig():
                cmd.append(f"--plugin-dir={plugin.path}")
            case _:
                raise ValueError(f"Unsupported plugin type: {plugin.type}")

    # Add extra args for future CLI flags
    for flag, value in options.extra_args.items():
        if awaits_initialize and flag == "await-initialize":
            continue  # Passed above already
        if options.sandbox is not None and (flag == "settings" or flag.startswith("settings=")):
            # _merged_settings() handles it; a second --settings flag would replace its value.
            continue
        if value is None:
            cmd.append(f"--{flag}")
        elif str(value).startswith("-"):
            # A dash-leading value in a separate token parses as a flag when the
            # option's value is optional; the equals form always binds (upstream #1127).
            cmd.append(f"--{flag}={value}")
        else:
            cmd.extend([f"--{flag}", value])

    # Resolve thinking config → --max-thinking-tokens
    match options.thinking:
        case ThinkingConfigAdaptive(display=display):
            cmd.append("--thinking=adaptive")
            if display:
                cmd.append(f"--thinking-display={display}")
        case ThinkingConfigEnabled(budget_tokens=budget, display=display):
            cmd.append(f"--max-thinking-tokens={budget}")
            if display:
                cmd.append(f"--thinking-display={display}")
        case ThinkingConfigDisabled():
            cmd.append("--thinking=disabled")

    if options.effort is not None:
        cmd.append(f"--effort={options.effort}")

    if options.disable_parallel_tool_use:
        cmd.append("--disable-parallel-tool-use")
    # Always use streaming mode with stdin (matching TypeScript SDK)
    # This allows agents and other large configs to be sent via initialize request
    return cmd


FINE_GRAINED_TOOL_STREAMING_ENV = "CLAUDE_CODE_ENABLE_FINE_GRAINED_TOOL_STREAMING"

# Env vars that make the CLI talk to a provider other than Anthropic's first-party API
# (the CLI's provider selection, as of 2.1.332)
_THIRD_PARTY_PROVIDER_ENV = (
    "CLAUDE_CODE_USE_BEDROCK",
    "CLAUDE_CODE_USE_VERTEX",
    "CLAUDE_CODE_USE_FOUNDRY",
    "CLAUDE_CODE_USE_ANTHROPIC_AWS",
    "CLAUDE_CODE_USE_ANTHROPIC_GOOGLE_CLOUD",
    "CLAUDE_CODE_USE_MANTLE",
    "CLAUDE_CODE_USE_GATEWAY",
)


def _env_truthy(value: str | None) -> bool:
    return value is not None and value.strip().lower() in {"1", "true", "yes", "on"}


def uses_first_party_api(env: Mapping[str, str]) -> bool:
    """Whether the CLI talks to Anthropic's API directly, given its environment.

    Mirrors the CLI: no third-party provider selected, and ``ANTHROPIC_BASE_URL``
    unset or pointing at ``api.anthropic.com``.
    """
    if any(_env_truthy(env.get(key)) for key in _THIRD_PARTY_PROVIDER_ENV):
        return False
    if not (base_url := env.get("ANTHROPIC_BASE_URL")):
        return True
    try:
        parts = urlsplit(base_url)
        port = parts.port
    except ValueError:
        return False
    return parts.hostname == "api.anthropic.com" and port is None


def fine_grained_tool_streaming_env(
    setting: bool | Literal["auto"],
    options_env: Mapping[str, str] | None = None,
    environ: Mapping[str, str] | None = None,
) -> str | None:
    """Value for ``CLAUDE_CODE_ENABLE_FINE_GRAINED_TOOL_STREAMING``, or None to leave it unset.

    ``True``/``False`` force it on/off. ``"auto"`` turns it on for Anthropic's first-party
    API and otherwise leaves the CLI's own default (off unless the CLI knows the
    provider and model support it). A value already in the parent environment wins in
    ``"auto"``; one in ``options.env`` always wins (set by the caller, not here).
    """
    match setting:
        case True:
            return "1"
        case False:
            return "0"
        case "auto":
            environ = os.environ if environ is None else environ
            if FINE_GRAINED_TOOL_STREAMING_ENV in environ:
                return None
            env = {**environ, **(options_env or {})}
            return "1" if uses_first_party_api(env) else None
        case _ as unreachable:
            assert_never(unreachable)


def get_env_vars(options: ClaudeAgentOptions) -> dict[str, str]:
    process_env = options.env

    # Enable file checkpointing if requested
    if options.enable_file_checkpointing:
        process_env["CLAUDE_CODE_ENABLE_SDK_FILE_CHECKPOINTING"] = "true"

    # Enable experimental agent teams feature
    if options.enable_agent_teams:
        process_env["CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS"] = "1"

    # Control ToolSearch behavior
    match options.enable_tool_search:
        case bool() as flag:
            process_env["ENABLE_TOOL_SEARCH"] = str(flag).lower()
        case "auto":
            process_env["ENABLE_TOOL_SEARCH"] = "auto"
        case int() as threshold:
            process_env["ENABLE_TOOL_SEARCH"] = f"auto:{threshold}"
        case None:
            pass

    # Set question preview format from toolConfig
    if (
        (opts := options.tool_config)
        and opts.ask_user_question
        and (fmt := opts.ask_user_question.preview_format)
    ):
        process_env["CLAUDE_CODE_QUESTION_PREVIEW_FORMAT"] = fmt
    # Fine-grained tool streaming: --include-partial-messages emits stream_event
    # messages, but the API buffers tool input unless the CLI sets
    # eager_input_streaming per tool, which this env var controls.
    if (
        fgts := fine_grained_tool_streaming_env(options.fine_grained_tool_streaming, options.env)
    ) is not None:
        process_env.setdefault(FINE_GRAINED_TOOL_STREAMING_ENV, fgts)
    process_env.setdefault("CLAUDE_CODE_EMIT_SESSION_STATE_EVENTS", "1")
    # MCP_CONNECTION_NONBLOCKING=true
    if cwd := options.cwd:
        process_env["PWD"] = str(cwd)
    return process_env
