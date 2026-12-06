"""read_session(types=...): only entries of those types, other lines skipped unparsed."""

import json
from typing import TYPE_CHECKING, Any

from clawd_code_sdk.storage.helpers import read_session
from clawd_code_sdk.storage.models import ClaudeUnknownEntry, ClaudeUserEntry


if TYPE_CHECKING:
    from pathlib import Path


def _user(uuid: str, text: str) -> dict[str, Any]:
    return {
        "type": "user",
        "uuid": uuid,
        "sessionId": "s1",
        "timestamp": "2026-12-01T10:00:00Z",
        "message": {"role": "user", "content": text},
    }


def _write(path: Path, *lines: dict[str, Any] | str) -> Path:
    path.write_text("\n".join(x if isinstance(x, str) else json.dumps(x) for x in lines) + "\n")
    return path


def test_only_the_asked_types_are_read(tmp_path: Path) -> None:
    path = _write(
        tmp_path / "s1.jsonl",
        _user("u1", "hi"),
        {"type": "last-prompt", "lastPrompt": "hi", "sessionId": "s1"},
        # Mentions the type in its content: passes the byte check, then is left out
        {"type": "future-entry", "note": '{"type": "user"}', "nested": {"type": "user"}},
        _user("u2", "again"),
    )
    entries = read_session(path, types={"user", "assistant"})
    assert all(isinstance(e, ClaudeUserEntry) for e in entries)
    assert [e.uuid for e in entries if isinstance(e, ClaudeUserEntry)] == ["u1", "u2"]
    assert len(read_session(path)) == 4  # Without a filter: every entry, as before


def test_a_line_that_fails_validation_is_still_kept_when_its_type_is_asked(
    tmp_path: Path,
) -> None:
    broken = {"type": "user", "uuid": "u1"}  # Missing required fields
    path = _write(tmp_path / "s1.jsonl", broken, "not json", '"a string"')
    [entry] = read_session(path, types={"user"})
    assert isinstance(entry, ClaudeUnknownEntry)
    assert entry.type == "user"
