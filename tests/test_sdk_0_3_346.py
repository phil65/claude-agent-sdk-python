"""Tool output fields added with @anthropic-ai/claude-agent-sdk 0.3.346 / Claude Code 2.1.346."""

from typing import Any

from pydantic import TypeAdapter, ValidationError
import pytest

from clawd_code_sdk.models.output_types import (
    MonitorOutput,
    ReadNotebookOutput,
    ReadTextOutput,
)


def _text_read(**extra: Any) -> dict[str, Any]:
    info = {"filePath": "/f", "content": "x", "numLines": 1, "startLine": 1, "totalLines": 1}
    return {"type": "text", "file": {**info, **extra}}


@pytest.mark.parametrize("reason", ["utf16be", "utf32le", "not_utf8", "nul", "utf16le_odd_length"])
def test_read_not_text(reason: str) -> None:
    output = TypeAdapter(ReadTextOutput).validate_python(_text_read(notText=reason))
    assert output["file"]["notText"] == reason


def test_read_not_text_rejects_unknown_reason() -> None:
    with pytest.raises(ValidationError):
        TypeAdapter(ReadTextOutput).validate_python(_text_read(notText="other"))


def test_read_notebook_part() -> None:
    adapter = TypeAdapter(ReadNotebookOutput)
    info: dict[str, Any] = {"filePath": "/n.ipynb", "cells": [{}]}
    part = {"firstCell": 3, "totalCells": 40}
    partial = adapter.validate_python({"type": "notebook", "file": {**info, "part": part}})
    assert partial["file"]["part"] == part
    assert "part" not in adapter.validate_python({"type": "notebook", "file": info})["file"]


def test_monitor_ends_with_final_response() -> None:
    output = TypeAdapter(MonitorOutput).validate_python({
        "taskId": "t1",
        "timeoutMs": 0,
        "endsWithFinalResponse": True,
    })
    assert output["endsWithFinalResponse"] is True
