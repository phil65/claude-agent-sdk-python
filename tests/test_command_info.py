"""The initialize response and its slash command infos as CLI 2.1.341 sends them.

The CLI added undocumented fields; strict (test) mode rejected every initialize response.
"""

from clawd_code_sdk.models.messages import (
    RateLimitInfo,
    ResultErrorMessage,
    ResultSuccessMessage,
)
from clawd_code_sdk.models.server_info import ClaudeCodeCommandInfo, ClaudeCodeServerInfo


def test_cli_2_1_341_command_fields() -> None:
    info = ClaudeCodeCommandInfo.model_validate({
        "name": "review",
        "description": "Review the current diff or a PR for bugs",
        "argumentHint": "",
        "builtin": True,
        "menuDescription": "Review the current diff or a PR for bugs",
        "descriptionEnding": " (project)",
        "hostLineRunsOwn": True,
    })
    assert info.menu_description == "Review the current diff or a PR for bugs"
    assert info.description_ending == " (project)"
    assert info.host_line_runs_own is True


def test_cli_2_1_358_command_source() -> None:
    command = {"name": "review", "description": "Review a PR", "argumentHint": ""}
    assert ClaudeCodeCommandInfo.model_validate(command).source is None
    assert ClaudeCodeCommandInfo.model_validate({**command, "source": "user"}).source == "user"


def test_cli_2_1_341_initialize_fields() -> None:
    info = ClaudeCodeServerInfo.model_validate({
        "sandbox_enabled": False,
        "stored_login_organization_uuid": "00000000-0000-4000-8000-000000000000",
        "work_in_flight": {"background_tasks": 0, "busy": False},
        "host_worded_ask_rules": True,
        "resumes_deferred_tool": True,
    })
    assert info.sandbox_enabled is False
    assert info.work_in_flight == {"background_tasks": 0, "busy": False}
    assert info.host_worded_ask_rules is True


def test_cli_2_1_341_message_fields() -> None:
    """``written_at`` on stream messages, ``sandbox_enabled`` on ``system/init``."""
    from clawd_code_sdk.models.system_messages import SessionStateChangedMessage

    msg = SessionStateChangedMessage.model_validate({
        "type": "system",
        "subtype": "session_state_changed",
        "state": "idle",
        "uuid": "u",
        "session_id": "s",
        "written_at": "2026-12-10T16:52:17.143Z",
    })
    assert msg.written_at == "2026-12-10T16:52:17.143Z"


def test_cli_2_1_358_rate_limit_scopes() -> None:
    scopes = {"others": {"1": {"at_limit": False}}}
    info = RateLimitInfo.model_validate({"status": "allowed", "usageScopes": scopes})
    assert info.usage_scopes == scopes


def test_cli_2_1_358_result_tool_calls() -> None:
    assert "tool_calls" in ResultSuccessMessage.model_fields
    assert "tool_calls" in ResultErrorMessage.model_fields
