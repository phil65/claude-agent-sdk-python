"""SubprocessCLITransport.close() must not leak cancellation into the caller.

Regression test for 1.2.0: tearing down the stderr reader inside the shielded
close() scope cancelled the host task, surfacing as a stray CancelledError
after close() returned.
"""

import asyncio
import logging
import stat
import sys
import textwrap
from typing import TYPE_CHECKING
from unittest.mock import patch

import anyio
import pytest

from clawd_code_sdk._errors import ProcessError
from clawd_code_sdk._internal.query import Query
from clawd_code_sdk._internal.transport import subprocess_cli
from clawd_code_sdk._internal.transport.subprocess_cli import SubprocessCLITransport
from clawd_code_sdk.models import ClaudeAgentOptions


if TYPE_CHECKING:
    from pathlib import Path


# The fake CLIs are shebang scripts: Windows cannot execute them.
posix_only = pytest.mark.skipif(
    sys.platform == "win32", reason="the fake CLI is a shebang script; Windows cannot execute it"
)


def _fake_cli(tmp_path: Path) -> Path:
    """A stand-in CLI: writes to stderr, then waits for stdin EOF."""
    script = tmp_path / "fake-claude"
    script.write_text(
        textwrap.dedent(
            f"""\
            #!{sys.executable}
            import sys
            sys.stderr.write("starting up\\n")
            sys.stderr.flush()
            sys.stdin.read()
            """
        )
    )
    script.chmod(script.stat().st_mode | stat.S_IEXEC)
    return script


@posix_only
async def test_close_does_not_cancel_caller(tmp_path: Path) -> None:
    stderr_lines: list[str] = []
    options = ClaudeAgentOptions(cli_path=_fake_cli(tmp_path), stderr=stderr_lines.append)
    transport = SubprocessCLITransport(options=options)
    await transport.connect()
    channel = transport._channel
    assert channel is not None
    assert channel.pid is not None
    assert transport.is_ready()
    await anyio.sleep(0.2)  # let the stderr reader pick up the line

    await transport.close()

    # A leaked cancellation would be delivered at the next checkpoint.
    await asyncio.sleep(0)
    await anyio.sleep(0.01)
    assert asyncio.current_task() is not None
    assert not asyncio.current_task().cancelling()  # type: ignore[union-attr]
    assert channel.returncode is not None
    assert channel.closed
    assert transport._channel is None
    assert not transport.is_ready()
    assert stderr_lines == ["starting up"]


@posix_only
async def test_close_from_cancelled_scope_still_reaps_child(tmp_path: Path) -> None:
    options = ClaudeAgentOptions(cli_path=_fake_cli(tmp_path))
    transport = SubprocessCLITransport(options=options)
    await transport.connect()
    channel = transport._channel
    assert channel is not None

    with anyio.CancelScope() as scope:
        scope.cancel()
        await transport.close()

    assert channel.returncode is not None
    assert transport._channel is None


def _chatty_cli(tmp_path: Path) -> Path:
    """A stand-in CLI that flushes 1 MB to stdout after stdin EOF, then exits 0."""
    script = tmp_path / "chatty-claude"
    script.write_text(
        textwrap.dedent(
            f"""\
            #!{sys.executable}
            import sys
            sys.stdin.read()
            line = '{{"type": "stream_event"}}' + " " * 1000 + "\\n"
            for _ in range(1000):
                sys.stdout.write(line)
            sys.stdout.flush()
            """
        )
    )
    script.chmod(script.stat().st_mode | stat.S_IEXEC)
    return script


@posix_only
async def test_close_drains_stdout_while_the_cli_exits(tmp_path: Path) -> None:
    """Unread stdout filled the pipe: the CLI blocked and was SIGTERMed after 5 s."""
    transport = SubprocessCLITransport(options=ClaudeAgentOptions(cli_path=_chatty_cli(tmp_path)))
    await transport.connect()
    channel = transport._channel
    assert channel is not None
    loop = asyncio.get_running_loop()
    start = loop.time()
    await transport.close()
    assert channel.returncode == 0
    assert loop.time() - start < 4


def _busy_cli(tmp_path: Path) -> Path:
    """A stand-in CLI that goes on working after stdin EOF, until SIGTERM (exit 0)."""
    script = tmp_path / "busy-claude"
    script.write_text(
        textwrap.dedent(
            f"""\
            #!{sys.executable}
            import signal, sys, time
            signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
            sys.stdin.read()
            time.sleep(60)
            """
        )
    )
    script.chmod(script.stat().st_mode | stat.S_IEXEC)
    return script


@posix_only
@pytest.mark.parametrize("busy", [True, False])
async def test_close_warns_when_it_stops_a_working_cli(
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
    busy: bool,
) -> None:
    caplog.set_level(logging.WARNING)
    monkeypatch.setattr(subprocess_cli, "_EXIT_GRACE_SECONDS", 2.0)
    cli = _busy_cli(tmp_path) if busy else _fake_cli(tmp_path)
    transport = SubprocessCLITransport(options=ClaudeAgentOptions(cli_path=cli))
    await transport.connect()
    await anyio.sleep(0.3)  # let the script install its signal handler
    await transport.close()
    assert ("was still running 2 seconds" in caplog.text) is busy


async def test_stderr_tail_is_bounded() -> None:
    """Stderr captured for ProcessError is bounded to the last 1000 lines."""
    transport = SubprocessCLITransport(options=ClaudeAgentOptions(cli_path=sys.executable))
    code = "import sys\nfor i in range(3000):\n    sys.stderr.write(f'{i}\\n')\nsys.exit(1)\n"
    with patch.object(transport, "_build_command", return_value=[sys.executable, "-c", code]):
        await transport.connect()
        try:
            with pytest.raises(ProcessError) as exc_info:
                async for _ in transport.read_messages():
                    pass
        finally:
            await transport.close()

    assert exc_info.value.exit_code == 1
    assert exc_info.value.stderr is not None
    lines = exc_info.value.stderr.splitlines()
    assert len(lines) == 1000
    assert lines[0] == "2000"
    assert lines[-1] == "2999"


@posix_only
async def test_cancelled_query_close_still_stops_the_cli(tmp_path: Path) -> None:
    """A close cancelled while an SDK MCP server shuts down (upstream c3ed7cf)."""
    options = ClaudeAgentOptions(cli_path=_fake_cli(tmp_path))
    transport = SubprocessCLITransport(options=options)
    await transport.connect()
    channel = transport._channel
    assert channel is not None
    query = Query(transport)
    stopping = asyncio.Event()

    class HangingBridge:
        async def aclose(self) -> None:
            stopping.set()
            await asyncio.Event().wait()

    query._sdk_mcp_bridges["slow"] = HangingBridge()  # type: ignore[assignment]
    await query.start()
    closing = asyncio.create_task(query.close())
    await stopping.wait()
    closing.cancel()
    with pytest.raises(asyncio.CancelledError):
        await closing
    assert channel.returncode is not None
    assert transport._channel is None
    assert await query._messages.get() is None  # a waiting reader ends


@posix_only
async def test_query_close_keeps_its_own_cancellation(tmp_path: Path) -> None:
    """A close cancelled while the reader winds down stops the CLI and stays cancelled."""
    options = ClaudeAgentOptions(cli_path=_fake_cli(tmp_path))
    transport = SubprocessCLITransport(options=options)
    await transport.connect()
    channel = transport._channel
    assert channel is not None
    query = Query(transport)
    winding_down, finish = asyncio.Event(), asyncio.Event()

    async def slow_reader() -> None:
        try:
            await asyncio.Event().wait()
        finally:
            winding_down.set()
            await finish.wait()

    query._read_task = reader = asyncio.create_task(slow_reader())
    await asyncio.sleep(0)
    closing = asyncio.create_task(query.close())
    await winding_down.wait()
    closing.cancel()
    with pytest.raises(asyncio.CancelledError):
        await closing
    assert channel.returncode is not None
    finish.set()
    await asyncio.wait({reader})
