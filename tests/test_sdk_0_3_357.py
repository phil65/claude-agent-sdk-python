"""Fields added with @anthropic-ai/claude-agent-sdk 0.3.347-0.3.357 / Claude Code 2.1.357."""

from typing import Any

from pydantic import TypeAdapter
import pytest

from clawd_code_sdk.client import parse_message
from clawd_code_sdk.models import APIRetrySystemMessage, ResultErrorMessage, ResultSuccessMessage
from clawd_code_sdk.models.control import (
    SDKControlGetTaskOutputResponse,
    SDKControlListPermissionRulesRequest,
)
from clawd_code_sdk.models.hooks import UserPromptSubmitHookInput
from clawd_code_sdk.models.output_types import GlobOutput, GrepOutput


def test_api_retry_waiting_for_a_usage_limit() -> None:
    message = parse_message({
        "type": "system",
        "subtype": "api_retry",
        "attempt": 1,
        "max_retries": 10,
        "retry_delay_ms": 60000,
        "error_status": 429,
        "error": "rate_limit",
        "usage_limit": {"rate_limit_type": "five_hour", "resets_at": 1766480400},
        "uuid": "u",
        "session_id": "s",
    })
    assert isinstance(message, APIRetrySystemMessage)
    assert message.usage_limit == {"rate_limit_type": "five_hour", "resets_at": 1766480400}


def test_result_of_an_ended_conversation() -> None:
    message = parse_message({
        "type": "result",
        "subtype": "success",
        "duration_ms": 1,
        "duration_api_ms": 1,
        "is_error": False,
        "num_turns": 1,
        "result": "",
        "stop_reason": None,
        "total_cost_usd": 0.0,
        "usage": {},
        "modelUsage": {},
        "permission_denials": [],
        "terminal_reason": "conversation_ended",
        "uuid": "u",
        "session_id": "s",
    })
    assert isinstance(message, ResultSuccessMessage | ResultErrorMessage)
    assert message.terminal_reason == "conversation_ended"


def test_prompt_hook_attachments() -> None:
    data: dict[str, Any] = {
        "hook_event_name": "UserPromptSubmit",
        "session_id": "s",
        "transcript_path": "/t",
        "cwd": "/w",
        "prompt": "look",
        "attachments": [
            {"type": "image", "media_type": "image/png", "file_path": "/tmp/a.png"},
            {"type": "document"},
        ],
    }
    parsed = TypeAdapter(UserPromptSubmitHookInput).validate_python(data)
    assert parsed["attachments"] == data["attachments"]


def test_task_output_names_its_task() -> None:
    data = {"output": "x", "total_bytes": 1, "truncated": False}
    assert SDKControlGetTaskOutputResponse.model_validate(data).task_id is None
    assert SDKControlGetTaskOutputResponse.model_validate({**data, "task_id": "t"}).task_id == "t"


def test_permission_rules_live_reply() -> None:
    request = SDKControlListPermissionRulesRequest(live_reply=True)
    assert request.model_dump(by_alias=True, exclude_none=True) == {
        "subtype": "list_permission_rules",
        "liveReply": True,
    }


@pytest.mark.parametrize("output", [GlobOutput, GrepOutput])
def test_search_stopped_by_a_message(output: Any) -> None:
    data = {"numFiles": 0, "filenames": [], "timedOut": True, "stoppedByMessage": True}
    if output is GlobOutput:
        data |= {"durationMs": 1, "truncated": False}
    assert TypeAdapter(output).validate_python(data)["stoppedByMessage"] is True
