"""Tests for the additions of @anthropic-ai/claude-agent-sdk 0.3.337 / Claude Code 2.1.337."""

from typing import Any

from clawd_code_sdk.models import (
    SDKHookCallbackRequest,
    TaskNotificationSystemMessage,
    ToolProgressMessage,
    UsageWindow,
    incoming_control_request_adapter,
    message_adapter,
)


BASE = {"uuid": "u1", "session_id": "s1"}


def test_interrupt_hook_callback_parses() -> None:
    hook_input: dict[str, Any] = {
        "session_id": "s1",
        "transcript_path": "/tmp/t.jsonl",
        "cwd": "/tmp",
        "hook_event_name": "Interrupt",
        "source": "user",
        "reason": "stop",
        "via": "client",
    }
    request = {"subtype": "hook_callback", "callback_id": "hook_0", "input": hook_input}
    parsed = incoming_control_request_adapter.validate_python(request)
    assert isinstance(parsed, SDKHookCallbackRequest)
    assert parsed.input["hook_event_name"] == "Interrupt"


def test_task_notification_closed_at_resume() -> None:
    data = {
        "type": "system",
        "subtype": "task_notification",
        "task_id": "t1",
        "status": "stopped",
        "reason": "unfinished_at_resume",
        "task_type": "local_agent",
        "duration_ms": 1200,
        "output_file": "/tmp/out",
        "summary": "",
        **BASE,
    }
    message = message_adapter.validate_python(data)
    assert isinstance(message, TaskNotificationSystemMessage)
    assert message.reason == "unfinished_at_resume"
    assert message.task_type == "local_agent"


def test_tool_progress_description() -> None:
    data = {
        "type": "tool_progress",
        "tool_use_id": "tu1",
        "tool_name": "Bash",
        "parent_tool_use_id": None,
        "elapsed_time_seconds": 1.5,
        "description": "Running tests",
        **BASE,
    }
    message = message_adapter.validate_python(data)
    assert isinstance(message, ToolProgressMessage)
    assert message.description == "Running tests"


def test_usage_window_utilization_precise() -> None:
    window = UsageWindow.model_validate({
        "utilization": 99,
        "utilization_precise": 99.4,
        "resets_at": None,
    })
    assert window.utilization_precise == 99.4
