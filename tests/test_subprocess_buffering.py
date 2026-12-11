"""Tests for subprocess transport buffering edge cases."""

import json
from pathlib import Path
import sys
import tempfile
from typing import Any
from unittest.mock import patch

import anyio
import pytest

from clawd_code_sdk._errors import CLIJSONDecodeError
from clawd_code_sdk._internal.transport.subprocess_cli import (
    _DEFAULT_MAX_BUFFER_SIZE,
    SubprocessCLITransport,
)
from clawd_code_sdk.models import ClaudeAgentOptions


_EMIT_CHUNKS_SCRIPT = (
    "import json, os, sys\n"
    "chunks = json.loads(open(sys.argv[1], encoding='utf-8').read())\n"
    "for chunk in chunks:\n"
    "    os.write(1, chunk.encode('utf-8'))\n"
)


async def _read_chunks(
    chunks: list[str],
    *,
    max_buffer_size: int | None = None,
) -> list[dict[str, Any]]:
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".json", delete=False) as f:
        json.dump(chunks, f)
        chunks_path = f.name

    opts = ClaudeAgentOptions(cli_path=sys.executable, max_buffer_size=max_buffer_size)
    transport = SubprocessCLITransport(options=opts)
    cmd = [sys.executable, "-c", _EMIT_CHUNKS_SCRIPT, chunks_path]
    try:
        with patch.object(transport, "_build_command", return_value=cmd):
            await transport.connect()
            try:
                return [msg async for msg in transport.read_messages()]
            finally:
                await transport.close()
    finally:
        Path(chunks_path).unlink(missing_ok=True)


async def _read_script(
    code: str,
    *,
    max_buffer_size: int | None = None,
) -> list[dict[str, Any]]:
    opts = ClaudeAgentOptions(cli_path=sys.executable, max_buffer_size=max_buffer_size)
    transport = SubprocessCLITransport(options=opts)
    cmd = [sys.executable, "-c", code]
    with patch.object(transport, "_build_command", return_value=cmd):
        await transport.connect()
        try:
            return [msg async for msg in transport.read_messages()]
        finally:
            await transport.close()


class TestSubprocessBuffering:
    """Test subprocess transport handling of buffered output."""

    def test_multiple_json_objects_on_single_line(self) -> None:
        """Test parsing when multiple JSON objects are concatenated on a single line.

        In some environments, stdout buffering can cause multiple distinct JSON
        objects to be delivered as a single line with embedded newlines.
        """

        async def _test() -> None:
            json_obj1 = {"type": "message", "id": "msg1", "content": "First message"}
            json_obj2 = {"type": "result", "id": "res1", "status": "completed"}
            buffered_line = json.dumps(json_obj1) + "\n" + json.dumps(json_obj2)
            messages = await _read_chunks([buffered_line])
            assert len(messages) == 2
            assert messages[0]["type"] == "message"
            assert messages[0]["id"] == "msg1"
            assert messages[0]["content"] == "First message"
            assert messages[1]["type"] == "result"
            assert messages[1]["id"] == "res1"
            assert messages[1]["status"] == "completed"

        anyio.run(_test)

    def test_json_with_embedded_newlines(self) -> None:
        """Test parsing JSON objects that contain newline characters in string values."""

        async def _test() -> None:
            json_obj1 = {"type": "message", "content": "Line 1\nLine 2\nLine 3"}
            json_obj2 = {"type": "result", "data": "Some\nMultiline\nContent"}
            buffered_line = json.dumps(json_obj1) + "\n" + json.dumps(json_obj2)
            messages = await _read_chunks([buffered_line])
            assert len(messages) == 2
            assert messages[0]["content"] == "Line 1\nLine 2\nLine 3"
            assert messages[1]["data"] == "Some\nMultiline\nContent"

        anyio.run(_test)

    def test_multiple_newlines_between_objects(self) -> None:
        """Test parsing with multiple newlines between JSON objects."""

        async def _test() -> None:
            json_obj1 = {"type": "message", "id": "msg1"}
            json_obj2 = {"type": "result", "id": "res1"}
            buffered_line = json.dumps(json_obj1) + "\n\n\n" + json.dumps(json_obj2)
            messages = await _read_chunks([buffered_line])
            assert len(messages) == 2
            assert messages[0]["id"] == "msg1"
            assert messages[1]["id"] == "res1"

        anyio.run(_test)

    def test_split_json_across_multiple_reads(self) -> None:
        """Test parsing when a single JSON object is split across multiple stream reads."""

        async def _test() -> None:
            json_obj = {
                "type": "assistant",
                "message": {
                    "content": [
                        {"type": "text", "text": "x" * 1000},
                        {
                            "type": "tool_use",
                            "id": "tool_123",
                            "name": "Read",
                            "input": {"file_path": "/test.txt"},
                        },
                    ]
                },
            }

            complete_json = json.dumps(json_obj)
            part1 = complete_json[:100]
            part2 = complete_json[100:250]
            part3 = complete_json[250:]
            messages = await _read_chunks([part1, part2, part3])
            assert len(messages) == 1
            assert messages[0]["type"] == "assistant"
            assert len(messages[0]["message"]["content"]) == 2

        anyio.run(_test)

    def test_large_minified_json(self) -> None:
        """Test parsing a large minified JSON (simulating the reported issue)."""

        async def _test() -> None:
            large_data = {"data": [{"id": i, "value": "x" * 100} for i in range(1000)]}
            json_obj = {
                "type": "user",
                "message": {
                    "role": "user",
                    "content": [
                        {
                            "tool_use_id": "toolu_016fed1NhiaMLqnEvrj5NUaj",
                            "type": "tool_result",
                            "content": json.dumps(large_data),
                        }
                    ],
                },
            }
            complete_json = json.dumps(json_obj)
            chunk_size = 64 * 1024
            chunks = [
                complete_json[i : i + chunk_size] for i in range(0, len(complete_json), chunk_size)
            ]
            messages = await _read_chunks(chunks)
            assert len(messages) == 1
            assert messages[0]["type"] == "user"
            assert (
                messages[0]["message"]["content"][0]["tool_use_id"]
                == "toolu_016fed1NhiaMLqnEvrj5NUaj"
            )

        anyio.run(_test)

    def test_buffer_size_exceeded(self) -> None:
        """Test that exceeding buffer size raises an appropriate error."""

        async def _test() -> None:
            size = _DEFAULT_MAX_BUFFER_SIZE + 1000
            code = (
                "import sys\n"
                f"sys.stdout.write('{{\"data\": \"' + 'x' * {size})\n"
                "sys.stdout.flush()\n"
            )
            with pytest.raises(CLIJSONDecodeError) as exc_info:
                await _read_script(code)

            assert "exceeded" in str(exc_info.value)
            assert "max_buffer_size" in str(exc_info.value)

        anyio.run(_test)

    def test_buffer_size_option(self) -> None:
        """Test that the configurable buffer size option is respected."""

        async def _test() -> None:
            custom_limit = 512
            huge_incomplete = '{"data": "' + "x" * (custom_limit + 10)
            with pytest.raises(CLIJSONDecodeError) as exc_info:
                await _read_chunks([huge_incomplete], max_buffer_size=custom_limit)

            assert f"max_buffer_size={custom_limit}b" in str(exc_info.value)

        anyio.run(_test)

    def test_mixed_complete_and_split_json(self) -> None:
        """Test handling a mix of complete and split JSON messages."""

        async def _test() -> None:
            msg1 = json.dumps({"type": "system", "subtype": "start"})
            large_msg = {
                "type": "assistant",
                "message": {"content": [{"type": "text", "text": "y" * 5000}]},
            }
            large_json = json.dumps(large_msg)
            msg3 = json.dumps({"type": "system", "subtype": "end"})
            lines = [
                msg1 + "\n",
                large_json[:1000],
                large_json[1000:3000],
                large_json[3000:] + "\n" + msg3,
            ]
            messages = await _read_chunks(lines)
            assert len(messages) == 3
            assert messages[0]["type"] == "system"
            assert messages[0]["subtype"] == "start"
            assert messages[1]["type"] == "assistant"
            assert len(messages[1]["message"]["content"][0]["text"]) == 5000
            assert messages[2]["type"] == "system"
            assert messages[2]["subtype"] == "end"

        anyio.run(_test)

    def test_oversized_message_fails_while_the_cli_waits(self) -> None:
        """An oversized frame raises at once, not when (if ever) the next frame comes.

        E.g. a permission request too large to read: the CLI then waits for its answer.
        """

        async def _test() -> None:
            code = (
                "import sys, time\n"
                'sys.stdout.write(\'{"type": "system", "subtype": "start"}\\n\')\n'
                "sys.stdout.flush()\n"
                "time.sleep(0.5)\n"
                "sys.stdout.write('{\"data\": \"' + 'x' * 2000 + '\"}\\n')\n"
                "sys.stdout.flush()\n"
                "time.sleep(30)\n"
            )
            seen: list[dict[str, Any]] = []

            async def consume() -> None:
                async for message in transport.read_messages():
                    seen.append(message)  # noqa: PERF401  (kept when it raises)

            opts = ClaudeAgentOptions(cli_path=sys.executable, max_buffer_size=512)
            transport = SubprocessCLITransport(options=opts)
            with patch.object(
                transport, "_build_command", return_value=[sys.executable, "-c", code]
            ):
                await transport.connect()
                try:
                    with anyio.fail_after(10), pytest.raises(CLIJSONDecodeError, match="exceeded"):
                        await consume()
                finally:
                    await transport.close()
            assert seen == [{"type": "system", "subtype": "start"}]

        anyio.run(_test)


if __name__ == "__main__":
    pytest.main([__file__, "-vv"])
