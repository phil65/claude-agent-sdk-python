"""Framing of what SubprocessCLITransport.write() hands to the stdio channel."""

import json
from typing import Any, cast

from clawd_code_sdk._internal.transport.subprocess_cli import SubprocessCLITransport
from clawd_code_sdk.models import ClaudeAgentOptions


class _RecordingChannel:
    """Stands in for stdiorpc.StdioChannel: records the lines sent."""

    def __init__(self) -> None:
        self.lines: list[str] = []
        self.stdin_closed = False
        self.returncode = None
        self.is_writable = True

    def send_nowait(self, line: str) -> None:
        self.lines.append(line)


def _transport() -> tuple[SubprocessCLITransport, _RecordingChannel]:
    transport = SubprocessCLITransport(ClaudeAgentOptions(cli_path="/x/claude"))
    channel = _RecordingChannel()
    transport._channel = cast("Any", channel)
    transport._ready = True
    return transport, channel


async def test_unicode_line_separators_stay_inside_the_frame() -> None:
    """U+2028/U+2029/U+0085 are valid unescaped in JSON strings: no frame break there."""
    message: dict[str, Any] = {"type": "user", "text": "a\u2028b\u2029c\x85d\x1ce"}
    transport, channel = _transport()
    await transport.write(json.dumps(message, ensure_ascii=False) + "\n")
    assert len(channel.lines) == 1
    assert json.loads(channel.lines[0]) == message


async def test_each_ndjson_line_is_one_frame() -> None:
    transport, channel = _transport()
    await transport.write('{"a":1}\n{"b":2}\n')
    assert channel.lines == ['{"a":1}', '{"b":2}']
