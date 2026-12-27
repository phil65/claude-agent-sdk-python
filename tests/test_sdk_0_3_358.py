"""Fields sent by Claude Code 2.1.358 that @anthropic-ai/claude-agent-sdk 0.3.358 leaves out."""

from typing import Any

import pytest

from clawd_code_sdk.client import parse_message
from clawd_code_sdk.models import RateLimitMessage, ResultErrorMessage, ResultSuccessMessage


SCOPES: dict[str, Any] = {
    "others": {"264d05e766ec": {"utilization": 0, "resets_at": 1798376400, "at_limit": False}}
}


@pytest.mark.parametrize(
    "scopes",
    [
        SCOPES,
        {"others": {}},
        {**SCOPES, "claimed": {"usage_scope": "x", "utilization": 1.0, "at_limit": True}},
        # The shape is internal to the CLI: a change must not make the message fail
        {"others": {"x": {"utilization": None, "resets_at": "soon", "new": 1}}, "claimed": "x"},
        {"others": None, "claimed": None, "new": []},
    ],
)
def test_rate_limit_usage_scopes(scopes: dict[str, Any]) -> None:
    message = parse_message({
        "type": "rate_limit_event",
        "rate_limit_info": {"status": "allowed", "usageScopes": scopes},
        "uuid": "u",
        "session_id": "s",
    })
    assert isinstance(message, RateLimitMessage)
    assert message.rate_limit_info.usage_scopes == scopes


@pytest.mark.parametrize(
    ("subtype", "message_type"),
    [("success", ResultSuccessMessage), ("error_max_turns", ResultErrorMessage)],
)
@pytest.mark.parametrize(
    "tool_calls",
    [
        {
            "refused": {"read_only": 0, "sent": 0, "may_change": 2},
            "not_refused": {"read_only": 3, "sent": 0, "may_change": 0},
        },
        {"refused": {"read_only": None, "new": "x"}, "not_refused": None, "new": 1},
    ],
)
def test_result_tool_calls(
    subtype: str,
    message_type: type[ResultSuccessMessage | ResultErrorMessage],
    tool_calls: dict[str, Any],
) -> None:
    data = {
        "type": "result",
        "subtype": subtype,
        "duration_ms": 1,
        "duration_api_ms": 1,
        "is_error": subtype != "success",
        "num_turns": 1,
        "stop_reason": None,
        "total_cost_usd": 0.0,
        "usage": {},
        "modelUsage": {},
        "permission_denials": [],
        "uuid": "u",
        "session_id": "s",
    }
    data |= {"result": ""} if subtype == "success" else {"errors": []}
    message = parse_message(data)
    assert isinstance(message, message_type)
    assert message.tool_calls is None
    message = parse_message({**data, "tool_calls": tool_calls})
    assert isinstance(message, message_type)
    assert message.tool_calls == tool_calls
