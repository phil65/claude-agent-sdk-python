"""Subprocess transport implementation using Claude Code CLI."""

import asyncio
from collections import deque
import contextlib
import json
import logging
from pathlib import Path
import platform
import time
from typing import TYPE_CHECKING, Any

import anyenv
import anyio
from anyio.to_thread import run_sync
from stdiorpc import ChannelClosedError, Framing, StdioChannel

from clawd_code_sdk._errors import (
    CLIConnectionError,
    CLIJSONDecodeError,
    CLINotFoundError,
    ProcessError,
)
from clawd_code_sdk._internal.transport import Transport
from clawd_code_sdk._internal.transport.subprocess_utils import (
    find_cli,
    get_env_vars,
    reject_windows_batch_cli,
    to_cli_args,
)
from clawd_code_sdk.models import ClaudeAgentOptions


if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Callable


logger = logging.getLogger(__name__)

_DEFAULT_MAX_BUFFER_SIZE = 10 * 1024 * 1024  # 10MB buffer limit
_EXIT_GRACE_SECONDS = 5.0
"""How long ``close()`` lets the CLI exit by itself once its input is closed."""
_STDERR_TAIL_LINES = 1000
"""stderr lines kept for the ProcessError message."""


def _is_truncated_json(text: str) -> bool:
    """Return True if *text* failed JSON parsing because it ended mid-value."""
    try:
        json.loads(text)
    except json.JSONDecodeError as err:
        if err.pos >= len(text) or err.msg.startswith("Unterminated string"):
            return True
        tail = text[err.pos :]
        return any(lit.startswith(tail) for lit in ("true", "false", "null"))
    return False


class SubprocessCLITransport(Transport):
    """Subprocess transport using Claude Code CLI backed by `stdiorpc.StdioChannel`."""

    def __init__(self, options: ClaudeAgentOptions | None = None) -> None:
        self._options = options or ClaudeAgentOptions()
        self._cli_path = str(opts) if (opts := self._options.cli_path) is not None else None
        self._channel: StdioChannel | None = None
        self._ready = False
        self._exit_error: Exception | None = None  # Track process exit errors
        self._read_error: Exception | None = None  # Track frame-limit / framing errors
        self._read_failed = asyncio.Event()
        """Set with ``_read_error``: wakes a reader waiting for a frame that won't come."""
        self._max_buffer_size = self._options.max_buffer_size or _DEFAULT_MAX_BUFFER_SIZE

    def is_ready(self) -> bool:
        """Check if transport is ready for communication."""
        return self._ready

    def _build_command(self) -> list[str]:
        """Build CLI command with arguments."""
        if self._cli_path is None:
            raise CLINotFoundError("CLI path not resolved. Call connect() first.")
        cmd = [
            self._cli_path,
            "--output-format",
            "stream-json",
            "--verbose",
            "--input-format",
            "stream-json",
            "--include-partial-messages",
            "--enable-auto-mode",
        ]
        cmd.extend(to_cli_args(self._options))
        return cmd

    async def connect(self) -> None:
        """Start subprocess."""
        if self._channel is not None:
            return
        if self._cli_path is None:
            self._cli_path = await run_sync(find_cli)
        # Before anything spawns it
        reject_windows_batch_cli(self._cli_path)

        cmd = self._build_command()
        # Remove CLAUDECODE from parent environment to prevent nesting detection
        # (unless explicitly set in options.env). This allows SDK usage from
        # within Claude Code (hooks, plugins, subagents).
        process_env: dict[str, str | None] = {
            "CLAUDECODE": None,
            "CLAUDE_CODE_ENTRYPOINT": "sdk-py",
            # "CLAUDE_CODE_SDK_VERSION": "xyz",
            **get_env_vars(self._options),
        }

        # Propagate active OTEL trace context to the CLI so its spans
        # parent under the caller's distributed trace. No-op if
        # opentelemetry-api is not installed or there's no active span.
        try:
            from opentelemetry import propagate

            carrier: dict[str, str] = {}
            propagate.inject(carrier)
            if "traceparent" in carrier:
                # Active span present: scrub stale inherited W3C context
                # (CI/k8s ambient env) before writing the fresh values, so
                # an inherited TRACESTATE isn't paired with a new
                # TRACEPARENT. Explicit ClaudeAgentOptions.env always wins.
                # Gate on the traceparent key (not carrier truthiness) so a
                # baggage-only / non-W3C carrier doesn't scrub a valid
                # inherited TRACEPARENT.
                for key in ("TRACEPARENT", "TRACESTATE"):
                    if key not in self._options.env:
                        process_env[key] = None
                for k, v in carrier.items():
                    key = k.upper()
                    if key not in self._options.env:
                        process_env[key] = v
        except Exception:
            logger.debug("OTEL trace context injection failed", exc_info=True)

        user_stderr = self._options.stderr
        on_stderr: Callable[[str], None] | None = None
        if user_stderr is not None:

            def _on_stderr(line: str) -> None:
                line_str = line.rstrip()
                if not line_str:
                    return
                # Isolate the callback per line so a raise in user code doesn't
                # abort control event draining and drop later lines.
                try:
                    user_stderr(line_str)
                except Exception:
                    logger.debug("stderr callback raised; continuing", exc_info=True)

            on_stderr = _on_stderr

        def _on_skipped(reason: str, preview: bytes) -> None:
            if reason == "oversized" and self._read_error is None:
                self._read_error = CLIJSONDecodeError(
                    f"JSON message exceeded max_buffer_size={self._max_buffer_size}b",
                    ValueError(f"Frame exceeded max_buffer_size={self._max_buffer_size}"),
                )
                # The CLI may now wait (e.g. for the answer to the dropped request)
                self._read_failed.set()
            elif reason == "invalid_utf8":
                logger.debug("Skipping invalid UTF-8 line from CLI stdout")

        try:
            self._channel = StdioChannel.spawn(
                cmd,
                cwd=self._options.cwd,
                env=process_env,
                user=self._options.user if platform.system() != "Windows" else None,
                framing=Framing.NDJSON,
                max_frame_bytes=self._max_buffer_size,
                skip_non_json=False,
                stderr_tail_lines=_STDERR_TAIL_LINES,
                on_stderr=on_stderr,
                on_skipped=_on_skipped,
                kill_on_exit=True,
                reject_windows_batch=True,
            )
            self._ready = True
            self._read_error = None
            self._read_failed.clear()
        except OSError as e:
            # Check if the error comes from a missing working directory (POSIX ENOENT or
            # Windows ERROR_DIRECTORY=267) before mapping FileNotFoundError to CLINotFoundError.
            if (cwd := self._options.cwd) and not Path(cwd).exists():
                error: Exception = CLIConnectionError(f"Working directory does not exist: {cwd}")
                self._exit_error = error
                raise error from e
            if isinstance(e, FileNotFoundError):
                error = CLINotFoundError(f"Claude Code not found at: {self._cli_path}")
                self._exit_error = error
                raise error from e
            error = CLIConnectionError(f"Failed to start Claude Code: {e}")
            self._exit_error = error
            raise error from e
        except Exception as e:
            error = CLIConnectionError(f"Failed to start Claude Code: {e}")
            self._exit_error = error
            raise error from e

    async def close(self) -> None:
        """Close the transport and clean up resources.

        Runs inside a shielded cancel scope so cleanup invoked from a cancelled
        task still closes stdin, waits for graceful exit, and escalates to
        SIGTERM/SIGKILL via ``StdioChannel.close()`` without orphaning the CLI.
        Logs a warning if the CLI had to be stopped, as its unfinished work is lost.
        """
        channel = self._channel
        if channel is None:
            self._ready = False
            return

        self._ready = False
        was_running = channel.returncode is None
        with anyio.CancelScope(shield=True):
            # Flushed first, so that a slow write doesn't count as the CLI's time to exit
            with contextlib.suppress(ChannelClosedError, TimeoutError):
                await channel.flush(5.0)
            started = time.monotonic()
            await channel.close(
                flush_timeout=0.1,
                graceful_timeout=_EXIT_GRACE_SECONDS,
                terminate_timeout=5.0,
            )
            # The channel doesn't say whether it had to signal the process: the exit code
            # doesn't either (the CLI handles SIGTERM), but the time does.
            if was_running and time.monotonic() - started >= _EXIT_GRACE_SECONDS:
                logger.warning(
                    "Claude Code (pid %s) was still running %.0f seconds after its input was "
                    "closed, so it was stopped. Unfinished work was lost, such as a reply in "
                    "progress or a background sub-agent. Read receive_response() to its end "
                    "(it waits for background sub-agents) before disconnecting.",
                    channel.pid,
                    _EXIT_GRACE_SECONDS,
                )
            self._channel = None
            self._exit_error = None
            self._read_error = None
            self._read_failed.clear()

    async def write(self, data: str) -> None:
        """Write raw data to the transport."""
        channel = self._channel
        if not self._ready or channel is None or channel.stdin_closed:
            raise CLIConnectionError("ProcessTransport is not ready for writing")

        if channel.returncode is not None:
            raise CLIConnectionError(f"Cannot write to terminated process: {channel.returncode=}")

        if self._exit_error:
            raise CLIConnectionError(
                f"Cannot write to process: {self._exit_error=}"
            ) from self._exit_error

        if not channel.is_writable:
            raise CLIConnectionError("ProcessTransport is not ready for writing")

        # Transport.write() receives NDJSON strings (typically terminated with '\n'),
        # whereas StdioChannel.send_nowait() appends '\n' and replaces embedded CR/LF
        # with spaces. Split lines so each JSON message is framed individually: on '\n'
        # only, as str.splitlines() also splits on U+2028/U+2029/U+0085, which JSON
        # keeps unescaped inside strings.
        try:
            for line in data.split("\n"):
                if line:
                    channel.send_nowait(line)
        except ChannelClosedError as e:
            self._ready = False
            self._exit_error = CLIConnectionError(f"Failed to write to process stdin: {e}")
            raise self._exit_error from e

    async def end_input(self) -> None:
        """End the input stream (close stdin)."""
        if self._channel is not None:
            self._channel.end_input()

    async def _recv_batch(self, channel: StdioChannel) -> list[bytes]:
        """The next frames (``[]`` at the end of stdout).

        Raises the read error (an oversized message) as soon as it happens: the frame was
        dropped, and the CLI may wait for an answer to it, so no later frame may come.
        """
        if self._read_error is not None:
            raise self._read_error
        batch = asyncio.ensure_future(channel.recv_batch())
        failed = asyncio.ensure_future(self._read_failed.wait())
        try:
            await asyncio.wait((batch, failed), return_when=asyncio.FIRST_COMPLETED)
        finally:
            for task in (batch, failed):
                if not task.done():
                    task.cancel()
            await asyncio.gather(batch, failed, return_exceptions=True)
        if self._read_error is not None:
            raise self._read_error
        return [] if batch.cancelled() else batch.result()  # cancelled: closed meanwhile

    async def read_messages(self) -> AsyncIterator[dict[str, Any]]:
        """Read and parse messages from the transport."""
        channel = self._channel
        if channel is None:
            raise CLIConnectionError("Not connected")

        frames: deque[bytes] = deque()

        async def next_frame() -> bytes | None:
            if not frames:
                frames.extend(await self._recv_batch(channel))
            return frames.popleft() if frames else None

        try:
            while (raw_frame := await next_frame()) is not None:
                if not raw_frame.startswith(b"{"):
                    logger.debug(
                        "Skipping non-JSON line from CLI stdout: %s",
                        raw_frame.decode("utf-8", errors="replace")[:200],
                    )
                    continue
                try:
                    data = anyenv.load_json(raw_frame, return_type=dict)
                except anyenv.JsonLoadError as e:
                    text = raw_frame.decode("utf-8", errors="replace")
                    if _is_truncated_json(text) and await next_frame() is None:
                        logger.debug(
                            "Dropping truncated JSON at end of CLI stdout: %s",
                            text[:200],
                        )
                        break
                    raise CLIJSONDecodeError(text[:200], e) from e
                yield data
        except GeneratorExit:  # Client disconnected
            return

        if self._read_error is not None:
            raise self._read_error

        returncode = await channel.wait()
        if returncode:
            stderr_lines = [line.rstrip() for line in channel.stderr_tail if line.rstrip()]
            stderr = "\n".join(stderr_lines) if stderr_lines else None
            self._exit_error = ProcessError("Command failed", exit_code=returncode, stderr=stderr)
            raise self._exit_error
