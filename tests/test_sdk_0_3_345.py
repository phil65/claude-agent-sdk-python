"""Wire fields added with @anthropic-ai/claude-agent-sdk 0.3.345 / Claude Code 2.1.345."""

from typing import Any

from pydantic import TypeAdapter

from clawd_code_sdk.models import ResultSuccessMessage, message_adapter
from clawd_code_sdk.models.control import (
    SDKControlPermissionRequest,
    SDKControlUpdateSettingsRequest,
)
from clawd_code_sdk.models.hooks import PreToolUseHookInput
from clawd_code_sdk.models.permissions import ToolPermissionContext


BASE = {"uuid": "u1", "session_id": "s1"}


def _result(**extra: Any) -> dict[str, Any]:
    return {
        **BASE,
        "type": "result",
        "subtype": "success",
        "duration_ms": 1,
        "duration_api_ms": 1,
        "is_error": False,
        "num_turns": 1,
        "total_cost_usd": 0.0,
        "stop_reason": "end_turn",
        "usage": {"input_tokens": 1, "output_tokens": 1, "service_tier": "standard"},
        **extra,
    }


def test_result_five_hour_line_and_nobody_to_ask() -> None:
    msg = message_adapter.validate_python(
        _result(
            terminal_reason="five_hour_line_reached",
            permission_denials=[
                {
                    "tool_name": "Bash",
                    "tool_use_id": "t1",
                    "tool_input": {"command": "ls"},
                    "auto_mode_unchecked": "nobody_to_ask",
                }
            ],
        )
    )
    assert isinstance(msg, ResultSuccessMessage)
    assert msg.terminal_reason == "five_hour_line_reached"
    assert msg.permission_denials[0]["auto_mode_unchecked"] == "nobody_to_ask"


def test_permission_request_non_blocking_reaches_context() -> None:
    req = SDKControlPermissionRequest(
        tool_name="Bash", input={"command": "ls"}, tool_use_id="t1", non_blocking=True
    )
    assert ToolPermissionContext.from_permission_request(req).non_blocking is True
    plain = SDKControlPermissionRequest(tool_name="Bash", input={}, tool_use_id="t2")
    assert ToolPermissionContext.from_permission_request(plain).non_blocking is False


def test_hook_input_model_and_context_window() -> None:
    data = {
        "session_id": "s1",
        "transcript_path": "/t.jsonl",
        "cwd": "/",
        "hook_event_name": "PreToolUse",
        "tool_name": "Bash",
        "tool_input": {},
        "tool_use_id": "t1",
        "model": "claude-opus-5-5[1m]",
        "context_window": {"context_window_size": 1_000_000},
    }
    hook_input = TypeAdapter(PreToolUseHookInput).validate_python(data)
    assert hook_input["model"] == "claude-opus-5-5[1m]"
    assert hook_input["context_window"]["context_window_size"] == 1_000_000


def test_update_settings_project_config() -> None:
    req = SDKControlUpdateSettingsRequest(
        source="projectConfig", settings={"hasClaudeMdExternalIncludesApproved": "true"}
    )
    assert req.model_dump()["source"] == "projectConfig"
