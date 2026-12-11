"""``--await-initialize`` on resumed launches, and a resumed deferred tool call (upstream 57b4e4b).

On a resume, Claude Code can rerun a tool call that a ``PreToolUse`` hook deferred before any
new prompt arrives. With ``--await-initialize`` it reads the initialize request (which registers
the hooks) first, so the call reaches the app's hooks, ``on_permission`` and in-process MCP
servers. Unlike upstream, the flag goes to every CLI (released wheels bundle none), and stdin stays
open until ``disconnect()``, so the answers to the call always reach the CLI.
"""

import json
from typing import TYPE_CHECKING, Any

import anyio
import pytest

from clawd_code_sdk import (
    ClaudeAgentOptions,
    ClaudeSDKClient,
    ContinueLatest,
    FromPR,
    HookMatcher,
    NewSession,
    PermissionResultAllow,
    ResultMessage,
    ResumeSession,
    create_sdk_mcp_server,
)
from clawd_code_sdk._internal.transport import Transport
from clawd_code_sdk._internal.transport.subprocess_utils import to_cli_args
from clawd_code_sdk.models import SessionStateChangedMessage
from clawd_code_sdk.models.mcp import McpStdioServerConfig


if TYPE_CHECKING:
    from collections.abc import AsyncIterator

    from clawd_code_sdk import HookContext, HookInput, HookJSONOutput, Message


FLAG = "--await-initialize"
SESSION = "0a1b2c3d-0000-4000-8000-000000000000"


# --- When the flag is passed -------------------------------------------------------------


@pytest.mark.parametrize(
    "options",
    [
        ClaudeAgentOptions(session=SESSION),
        ClaudeAgentOptions(session=ResumeSession(session_id=SESSION)),
        ClaudeAgentOptions(session=ResumeSession(session_id=SESSION, fork=True)),
        ClaudeAgentOptions(session=ResumeSession(session_id=SESSION, at_message="m")),
        ClaudeAgentOptions(session=ContinueLatest()),
        ClaudeAgentOptions(session=FromPR(pr=123)),
        ClaudeAgentOptions(extra_args={"resume": SESSION}),
        ClaudeAgentOptions(extra_args={f"resume={SESSION}": None}),
        ClaudeAgentOptions(extra_args={"continue": None}),
        ClaudeAgentOptions(extra_args={"from-pr": "123"}),
    ],
    ids=[
        "shorthand",
        "resume",
        "fork",
        "at-message",
        "continue",
        "from-pr",
        "extra-args-resume",
        "extra-args-resume-in-key",
        "extra-args-continue",
        "extra-args-from-pr",
    ],
)
def test_resumed_launch_gets_the_flag_once(options: ClaudeAgentOptions) -> None:
    assert to_cli_args(options).count(FLAG) == 1


@pytest.mark.parametrize(
    "session",
    [None, NewSession(), NewSession(session_id=SESSION)],
    ids=["default", "new", "new-with-id"],
)
def test_new_session_gets_no_flag(session: NewSession | None) -> None:
    assert FLAG not in to_cli_args(ClaudeAgentOptions(session=session))


def test_any_cli_gets_the_flag() -> None:
    """No bundled-CLI check (owner's decision): Claude Code 2.1.261 is the minimum."""
    options = ClaudeAgentOptions(cli_path="/usr/bin/claude", session=SESSION)
    assert FLAG in to_cli_args(options)


@pytest.mark.parametrize(
    "extra_args",
    [
        {"sdk-url": "wss://example.test/session"},
        {"sdk-url": None},
        {"sdk-url=wss://example.test/session": None},
    ],
    ids=["value", "no-value", "value-in-key"],
)
def test_sdk_url_leaves_the_flag_off(extra_args: dict[str, str | None]) -> None:
    # The CLI refuses --sdk-url together with --await-initialize
    servers = {"stdio": McpStdioServerConfig(command="/srv")}
    options = ClaudeAgentOptions(session=SESSION, mcp_servers=servers, extra_args=extra_args)
    args = to_cli_args(options)
    assert FLAG not in args
    assert options.initialize_mcp_servers() is None  # The servers go in --mcp-config then
    assert "--mcp-config" in args


def test_similar_extra_arg_keeps_the_flag() -> None:
    options = ClaudeAgentOptions(session=SESSION, extra_args={"sdk-url-suffix": None})
    assert FLAG in to_cli_args(options)


def test_resume_and_initialize_delivery_pass_the_flag_once() -> None:
    servers = {"stdio": McpStdioServerConfig(command="/srv")}
    options = ClaudeAgentOptions(session=SESSION, mcp_servers=servers)
    assert options.initialize_mcp_servers() is not None
    assert to_cli_args(options).count(FLAG) == 1


@pytest.mark.parametrize("session", [None, SESSION], ids=["new", "resume"])
def test_flag_in_extra_args_is_passed_once(session: str | None) -> None:
    options = ClaudeAgentOptions(session=session, extra_args={"await-initialize": None})
    assert to_cli_args(options).count(FLAG) == 1


# --- A resumed deferred tool call reaches the app's callbacks ----------------------------


REQUEST_ID = "deferred-call"
HOOK_REQUEST = {
    "subtype": "hook_callback",
    "callback_id": "hook_0",
    "input": {
        "session_id": "s",
        "transcript_path": "/tmp/t",
        "cwd": "/",
        "hook_event_name": "PreToolUse",
        "tool_name": "Bash",
        "tool_input": {"command": "ls"},
        "tool_use_id": "toolu_deferred",
    },
    "tool_use_id": "toolu_deferred",
}
PERMISSION_REQUEST = {
    "subtype": "can_use_tool",
    "tool_name": "Bash",
    "input": {"command": "ls"},
    "tool_use_id": "toolu_deferred",
}
MCP_REQUEST = {
    "subtype": "mcp_message",
    "server_name": "tools",
    "message": {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {
            "protocolVersion": "2025-06-18",
            "capabilities": {},
            "clientInfo": {"name": "claude-code", "version": "2.1.345"},
        },
    },
}


def _result(stop_reason: str) -> dict[str, Any]:
    return {
        "type": "result",
        "subtype": "success",
        "uuid": "result-1",
        "session_id": "s",
        "duration_ms": 1,
        "duration_api_ms": 1,
        "is_error": False,
        "num_turns": 1,
        "total_cost_usd": 0.0,
        "stop_reason": stop_reason,
        "model_usage": {},
        "permission_denials": [],
        "usage": {
            "input_tokens": 1,
            "output_tokens": 1,
            "cache_creation_input_tokens": 0,
            "cache_read_input_tokens": 0,
        },
    }


def _state(state: str) -> dict[str, Any]:
    return {
        "type": "system",
        "subtype": "session_state_changed",
        "state": state,
        "session_id": "s",
        "uuid": f"state-{state}",
    }


class _ResumedCli(Transport):
    """Plays Claude Code resuming a session with a tool call that a hook deferred.

    It answers initialize with ``init_reply`` and then, with ``request``, asks the app
    about the deferred call (as CLI 2.1.337+ does: it starts the call, then answers). Once
    the app has answered, it sends a result and "idle". Without ``request`` (nothing to
    rerun) it sends nothing more.
    """

    def __init__(self, init_reply: dict[str, Any], request: dict[str, Any] | None) -> None:
        self.init_reply = init_reply
        self.request = request
        self.lines: list[dict[str, Any]] = []
        self.events: list[str] = []
        self.answer: dict[str, Any] | None = None
        self._send, self._receive = anyio.create_memory_object_stream[dict[str, Any]](32)

    async def connect(self) -> None:
        pass

    def is_ready(self) -> bool:
        return True

    async def write(self, data: str) -> None:
        for line in data.splitlines():
            frame = json.loads(line)
            self.lines.append(frame)
            match frame:
                case {"type": "control_request", "request": {"subtype": "initialize"}}:
                    if self.request is not None:
                        await self._send.send(_state("running"))
                    reply = {
                        "subtype": "success",
                        "request_id": frame["request_id"],
                        "response": self.init_reply,
                    }
                    await self._send.send({"type": "control_response", "response": reply})
                    if self.request is not None:
                        request = {"request_id": REQUEST_ID, "request": self.request}
                        await self._send.send({"type": "control_request", **request})
                case {"type": "control_response", "response": {"request_id": "deferred-call"}}:
                    self.answer = frame["response"]
                    self.events.append("call answered")
                    await self._send.send(_result("end_turn"))
                    await self._send.send(_state("idle"))

    async def end_input(self) -> None:
        self.events.append("input closed")

    async def close(self) -> None:
        self.events.append("closed")
        self._send.close()

    async def read_messages(self) -> AsyncIterator[dict[str, Any]]:
        async for message in self._receive:
            yield message


async def _allow_hook(
    input_data: HookInput, tool_use_id: str | None, context: HookContext
) -> HookJSONOutput:
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "allow"}}


async def _allow_tool(*_: Any) -> PermissionResultAllow:
    return PermissionResultAllow()


def _callback_options(callback: str) -> dict[str, Any]:
    match callback:
        case "hooks":
            return {"hooks": {"PreToolUse": [HookMatcher(hooks=[_allow_hook])]}}
        case "on_permission":
            return {"on_permission": _allow_tool}
        case _:
            return {"mcp_servers": {"tools": create_sdk_mcp_server("tools")}}


async def _resume(cli: _ResumedCli, options: dict[str, Any]) -> tuple[str, list[Message]]:
    """Resume, collect the run, disconnect; returns the session state right after connect."""
    client = ClaudeSDKClient(ClaudeAgentOptions(session=SESSION, **options), transport=cli)
    with anyio.fail_after(5):
        await client.connect()
        state_after_connect = client.session_state
        try:
            messages = [m async for m in client.receive_response()]
        finally:
            await client.disconnect()
    return state_after_connect, messages


DEFERRED: dict[str, Any] = {"commands": [], "resumes_deferred_tool": True}
RUNNING: dict[str, Any] = {"commands": [], "session_state": "running"}


@pytest.mark.parametrize(
    ("callback", "request_"),
    [
        ("hooks", HOOK_REQUEST),
        ("on_permission", PERMISSION_REQUEST),
        ("sdk_mcp_server", MCP_REQUEST),
    ],
    ids=["hooks", "on_permission", "sdk_mcp_server"],
)
@pytest.mark.parametrize("init_reply", [DEFERRED, RUNNING], ids=["field", "running"])
async def test_deferred_call_reaches_the_app(
    callback: str, request_: dict[str, Any], init_reply: dict[str, Any]
) -> None:
    cli = _ResumedCli(init_reply, request_)
    state_after_connect, messages = await _resume(cli, _callback_options(callback))

    # Stdin stays open until disconnect(): the answer reaches the CLI before the result
    assert cli.events == ["call answered", "closed"]
    assert cli.answer is not None
    assert cli.answer["subtype"] == "success", cli.answer
    assert [m.stop_reason for m in messages if isinstance(m, ResultMessage)] == ["end_turn"]
    assert isinstance(messages[-1], SessionStateChangedMessage)
    assert state_after_connect == "running"


async def test_hook_answer_is_followed() -> None:
    cli = _ResumedCli(RUNNING, HOOK_REQUEST)
    await _resume(cli, _callback_options("hooks"))
    assert cli.answer is not None
    output = cli.answer["response"]["hookSpecificOutput"]
    assert output["permissionDecision"] == "allow"


@pytest.mark.parametrize(
    ("init_reply", "state"),
    [
        ({"commands": []}, "idle"),
        ({"commands": [], "session_state": "idle"}, "idle"),
        ({"commands": [], "session_state": "requires_action"}, "requires_action"),
        ({"commands": [], "session_state": "unknown"}, "idle"),
        ({"commands": [], "session_state": "idle", "resumes_deferred_tool": True}, "running"),
    ],
    ids=["absent", "idle", "requires-action", "unknown", "field-over-idle"],
)
async def test_session_state_from_the_initialize_answer(
    init_reply: dict[str, Any], state: str
) -> None:
    cli = _ResumedCli(init_reply, None)
    client = ClaudeSDKClient(ClaudeAgentOptions(session=SESSION), transport=cli)
    with anyio.fail_after(5):
        await client.connect()
        try:
            assert client.session_state == state
        finally:
            await client.disconnect()


# --- Under the flag, the CLI exits unless initialize is the first stdin line --------------


async def test_initialize_is_the_first_stdin_line_with_a_prompt() -> None:
    cli = _ResumedCli({"commands": []}, None)
    client = ClaudeSDKClient(ClaudeAgentOptions(session=SESSION), transport=cli)
    with anyio.fail_after(5):
        await client.connect()
        try:
            await client.query("hello")
        finally:
            await client.disconnect()
    assert [line["type"] for line in cli.lines] == ["control_request", "user"]
    assert cli.lines[0]["request"]["subtype"] == "initialize"


async def test_initialize_is_the_first_stdin_line_with_sdk_mcp_servers() -> None:
    """The in-process servers' manifests are captured in-process, not over stdin."""
    cli = _ResumedCli({"commands": []}, None)
    options = ClaudeAgentOptions(session=SESSION, **_callback_options("sdk_mcp_server"))
    client = ClaudeSDKClient(options, transport=cli)
    with anyio.fail_after(5):
        await client.connect()
        await client.disconnect()
    assert cli.lines[0]["type"] == "control_request"
    assert cli.lines[0]["request"]["subtype"] == "initialize"
