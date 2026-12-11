"""Replaying stored transcripts as wire messages (storage/replay.py)."""

from typing import Any

from pydantic import TypeAdapter

from clawd_code_sdk.models import (
    AssistantMessage,
    ResultErrorMessage,
    ResultMessage,
    ResultSuccessMessage,
    StreamEvent,
    UserMessage,
)
from clawd_code_sdk.storage.models import ClaudeJSONLEntry
from clawd_code_sdk.storage.replay import replay_entries


ADAPTER = TypeAdapter[list[ClaudeJSONLEntry]](list[ClaudeJSONLEntry])
_clock = iter(range(10_000))


def _base(uuid: str, parent: str | None, **extra: Any) -> dict[str, Any]:
    ts = f"2026-01-01T00:00:{next(_clock):05d}Z"
    return {"uuid": uuid, "parentUuid": parent, "sessionId": "s1", "timestamp": ts, **extra}


def _user(uuid: str, parent: str | None, text: str = "hi") -> dict[str, Any]:
    return _base(uuid, parent, type="user", message={"role": "user", "content": text})


def _tool_result(uuid: str, parent: str, call_id: str) -> dict[str, Any]:
    content = [{"type": "tool_result", "tool_use_id": call_id, "content": "ok"}]
    return _base(uuid, parent, type="user", message={"role": "user", "content": content})


def _assistant(
    uuid: str,
    parent: str,
    msg_id: str,
    *,
    block: dict[str, Any] | None = None,
    output_tokens: int = 5,
    **extra: Any,
) -> dict[str, Any]:
    message = {
        "model": "m",
        "id": msg_id,
        "role": "assistant",
        "content": [block or {"type": "text", "text": "done"}],
        "usage": {"input_tokens": 10, "output_tokens": output_tokens},
    }
    return _base(uuid, parent, type="assistant", message=message, **extra)


def _tool_use(call_id: str) -> dict[str, Any]:
    return {"type": "tool_use", "id": call_id, "name": "Read", "input": {}}


def _attachment(uuid: str, parent: str) -> dict[str, Any]:
    return _base(uuid, parent, type="attachment", attachment={"type": "date", "date": "x"})


def _entries(*raw: dict[str, Any]) -> list[ClaudeJSONLEntry]:
    return ADAPTER.validate_python(list(raw))


def _kinds(messages: list[Any]) -> list[str]:
    kinds = []
    for m in messages:
        match m:
            case StreamEvent(event=event):
                kinds.append(event.type)
            case _:
                kinds.append(type(m).__name__)
    return kinds


def test_stream_events_wrap_each_block_of_a_response() -> None:
    entries = _entries(
        _user("u1", None),
        _assistant("a1", "u1", "m1", block={"type": "thinking", "thinking": "hm", "signature": ""}),
        _assistant("a2", "a1", "m1", block=_tool_use("c1")),
        _tool_result("r1", "a2", "c1"),
    )
    kinds = _kinds(list(replay_entries(entries, include_stream_events=True)))
    assert kinds == [
        "UserMessage",
        "message_start",
        "content_block_start",
        "content_block_delta",
        "AssistantMessage",
        "content_block_stop",
        "content_block_start",
        "content_block_delta",
        "AssistantMessage",
        "content_block_stop",
        "message_delta",
        "UserMessage",
        "message_stop",
    ]


def test_synthetic_result_dedupes_usage_per_api_message() -> None:
    """Storage repeats a response's usage on each of its blocks: count it once."""
    entries = _entries(
        _user("u1", None),
        _assistant("a1", "u1", "m1", block=_tool_use("c1")),
        _assistant("a2", "a1", "m1"),
        _tool_result("r1", "a2", "c1"),
        _assistant("a3", "r1", "m2", output_tokens=7),
    )
    for stream in (False, True):
        messages = list(replay_entries(entries, include_result=True, include_stream_events=stream))
        [result] = [m for m in messages if isinstance(m, ResultMessage)]
        assert isinstance(result, ResultSuccessMessage)
        assert result.num_turns == 2
        assert (result.usage.input_tokens, result.usage.output_tokens) == (20, 12)
        assert messages[-1] is result


def test_api_error_turn_gives_an_error_result() -> None:
    entries = _entries(_user("u1", None), _assistant("a1", "u1", "m1", isApiErrorMessage=True))
    [*_, result] = replay_entries(entries, include_result=True)
    assert isinstance(result, ResultErrorMessage)
    assert result.subtype == "error_during_execution"


def test_one_result_per_turn() -> None:
    entries = _entries(
        _user("u1", None),
        _assistant("a1", "u1", "m1"),
        _user("u2", "a1", "again"),
        _assistant("a2", "u2", "m2"),
    )
    for stream in (False, True):
        messages = list(replay_entries(entries, include_result=True, include_stream_events=stream))
        types = [type(m) for m in messages if not isinstance(m, StreamEvent)]
        assert types == [
            UserMessage,
            AssistantMessage,
            ResultSuccessMessage,
            UserMessage,
            AssistantMessage,
            ResultSuccessMessage,
        ]


def test_entry_between_tool_use_and_result_keeps_the_turn_whole() -> None:
    """An attachment before a tool result must not end the turn (stream mode did)."""
    entries = _entries(
        _user("u1", None),
        _assistant("a1", "u1", "m1", block=_tool_use("c1")),
        _attachment("x1", "a1"),
        _tool_result("r1", "x1", "c1"),
        _assistant("a2", "r1", "m2"),
    )
    for stream in (False, True):
        messages = list(replay_entries(entries, include_result=True, include_stream_events=stream))
        results = [m for m in messages if isinstance(m, ResultMessage)]
        assert len(results) == 1, f"stream={stream}"
        assert results[0].num_turns == 2
        assert messages[-1] is results[0]
