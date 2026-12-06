"""Regression tests for NDJSON line framing (upstream #1083).

Subprocess stdout arrives in arbitrary OS pipe chunks, not lines. Stripping
chunks used to drop whitespace wherever a read boundary fell inside a JSON
string value.
"""

import json
from pathlib import Path
import sys
import tempfile
from typing import Any
from unittest.mock import patch

import anyio
import pytest

from clawd_code_sdk._errors import CLIJSONDecodeError
from clawd_code_sdk._internal.transport.subprocess_cli import SubprocessCLITransport
from clawd_code_sdk.models import ClaudeAgentOptions


_EMIT_CHUNKS_SCRIPT = (
    "import json, os, sys, time\n"
    "chunks = json.loads(open(sys.argv[1], encoding='utf-8').read())\n"
    "delay = float(sys.argv[2])\n"
    "for chunk in chunks:\n"
    "    os.write(1, chunk.encode('utf-8'))\n"
    "    if delay:\n"
    "        time.sleep(delay)\n"
)


async def _parse(
    chunks: list[str],
    max_buffer_size: int = 10_000_000,
    *,
    delay: float = 0.0,
) -> list[dict[str, Any]]:
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".json", delete=False) as f:
        json.dump(chunks, f)
        chunks_path = f.name

    opts = ClaudeAgentOptions(cli_path=sys.executable, max_buffer_size=max_buffer_size)
    transport = SubprocessCLITransport(options=opts)
    cmd = [sys.executable, "-c", _EMIT_CHUNKS_SCRIPT, chunks_path, str(delay)]
    try:
        with patch.object(transport, "_build_command", return_value=cmd):
            await transport.connect()
            try:
                return [msg async for msg in transport.read_messages()]
            finally:
                await transport.close()
    finally:
        Path(chunks_path).unlink(missing_ok=True)


@pytest.mark.parametrize("boundary", [1, 7, 12, 13, 14, 40])
def test_whitespace_at_chunk_boundary_is_preserved(boundary: int) -> None:
    text = "word " * 20 + "\t tail  "
    line = json.dumps({"type": "assistant", "text": text}) + "\n"
    # Put the read boundary right next to a space inside the string value.
    cut = line.index("word ") + boundary
    messages = anyio.run(lambda: _parse([line[:cut], line[cut:]], delay=0.005))
    assert messages == [{"type": "assistant", "text": text}]


def test_many_small_chunks_reassemble_exactly() -> None:
    text = " a  b   c " * 1000
    line = json.dumps({"type": "x", "text": text}) + "\n"
    chunks = [line[i : i + 3] for i in range(0, len(line), 3)]
    assert anyio.run(_parse, chunks) == [{"type": "x", "text": text}]


def test_trailing_message_without_newline_is_yielded() -> None:
    assert anyio.run(_parse, ['{"a": 1}\n{"b": 2}']) == [{"a": 1}, {"b": 2}]


def test_truncated_trailing_json_is_dropped() -> None:
    assert anyio.run(_parse, ['{"a": 1}\n{"b": ']) == [{"a": 1}]


def test_truncated_mid_stream_json_raises() -> None:
    with pytest.raises(CLIJSONDecodeError):
        anyio.run(_parse, ['{"a": \n{"b": 2}\n'])


def test_non_json_lines_are_skipped() -> None:
    chunks = ["[SandboxDebug] hello\n", '{"a": 1}\r\n', "\n", "   \n"]
    assert anyio.run(_parse, chunks) == [{"a": 1}]


def test_corrupt_complete_line_raises() -> None:
    with pytest.raises(CLIJSONDecodeError):
        anyio.run(_parse, ['{"a": oops}\n'])


def test_buffer_limit_applies_to_incomplete_line() -> None:
    with pytest.raises(CLIJSONDecodeError):
        anyio.run(_parse, ['{"a": "' + "x" * 200], 100)


def test_partial_tail_chunks_across_newlines() -> None:
    chunks = ["debug ", "prefix\n", '{"a":', ' 1}\n\n{"b":', " 2}"]
    assert anyio.run(lambda: _parse(chunks, delay=0.002)) == [{"a": 1}, {"b": 2}]
