"""Inline settings sent in the initialize request (`settings_delivery="initialize"`)."""

import json
from typing import TYPE_CHECKING, Any

import anyio
import pytest

from clawd_code_sdk import ClaudeSDKClient
from clawd_code_sdk._errors import CLIConnectionError
from clawd_code_sdk._internal.transport import Transport
from clawd_code_sdk._internal.transport.subprocess_utils import to_cli_args
from clawd_code_sdk.models import ClaudeAgentOptions
from clawd_code_sdk.models.settings import Sandbox


if TYPE_CHECKING:
    from collections.abc import AsyncIterator
    from pathlib import Path


class _InitializeTransport(Transport):
    """Answers the initialize request with `answer` and records what was sent."""

    def __init__(self, answer: dict[str, Any]) -> None:
        self.answer = answer
        self.sent: list[dict[str, Any]] = []
        self._send, self._receive = anyio.create_memory_object_stream[dict[str, Any]](10)

    async def connect(self) -> None:
        pass

    async def write(self, data: str) -> None:
        message = json.loads(data)
        self.sent.append(message)
        if message.get("type") == "control_request":
            response = {"subtype": "success", "request_id": message["request_id"]}
            await self._send.send({
                "type": "control_response",
                "response": response | {"response": self.answer},
            })

    async def read_messages(self) -> AsyncIterator[dict[str, Any]]:
        async for message in self._receive:
            yield message

    async def close(self) -> None:
        self._send.close()

    async def end_input(self) -> None:
        pass


def _options(**kwargs: Any) -> ClaudeAgentOptions:
    settings = '{"env": {"ANTHROPIC_API_KEY": "s3cret"}}'
    return ClaudeAgentOptions(settings=settings, **kwargs)


def _initialize_request(transport: _InitializeTransport) -> dict[str, Any]:
    [initialize] = [m for m in transport.sent if m.get("type") == "control_request"]
    request: dict[str, Any] = initialize["request"]
    return request


def test_flags_announce_settings_and_keep_them_off_argv() -> None:
    args = to_cli_args(_options(cli_path="/x/claude"))
    assert "--await-initialize" in args
    assert "--initialize-fields=settings" in args
    assert "--settings" not in args
    assert not any("s3cret" in a for a in args)


def test_default_delivery_is_initialize() -> None:
    options = _options(cli_path="/x/claude")
    assert options.settings_delivery == "initialize"
    args = to_cli_args(options)
    assert "--await-initialize" in args
    assert "--initialize-fields=settings" in args
    assert "--settings" not in args
    assert options.initialize_settings() == {"env": {"ANTHROPIC_API_KEY": "s3cret"}}


def test_argv_delivery_uses_settings_flag() -> None:
    options = _options(cli_path="/x/claude", settings_delivery="argv")
    args = to_cli_args(options)
    assert "--initialize-fields=settings" not in args
    assert json.loads(args[args.index("--settings") + 1]) == {
        "env": {"ANTHROPIC_API_KEY": "s3cret"}
    }


def test_sdk_url_keeps_argv() -> None:
    options = _options(cli_path="/x/claude", extra_args={"sdk-url": "wss://x"})
    assert options.initialize_settings() is None
    assert options.build_settings_value() is not None


def test_settings_file_path_stays_on_argv(tmp_path: Path) -> None:
    path = tmp_path / "settings.json"
    options = ClaudeAgentOptions(settings=path, settings_delivery="initialize")
    assert options.initialize_settings() is None
    assert options.build_settings_value() == str(path)


def test_inline_json_string_and_sandbox_are_merged() -> None:
    options = ClaudeAgentOptions(
        settings='{"permissions": {"deny": ["Bash(rm:*)"]}}',
        sandbox=Sandbox(enabled=True),
        settings_delivery="initialize",
    )
    settings = options.initialize_settings()
    assert settings is not None
    assert settings["permissions"] == {"deny": ["Bash(rm:*)"]}
    assert settings["sandbox"]["enabled"] is True
    assert options.build_settings_value() is None


def test_no_settings_sends_nothing() -> None:
    options = ClaudeAgentOptions(settings_delivery="initialize", cli_path="/x/claude")
    assert options.initialize_settings() is None
    assert "--initialize-fields=settings" not in to_cli_args(options)


async def test_settings_are_sent_and_must_be_applied() -> None:
    transport = _InitializeTransport({"settings_applied": True})
    client = ClaudeSDKClient(_options(), transport=transport)
    await client.connect()
    await client.disconnect()
    assert _initialize_request(transport)["settings"] == {"env": {"ANTHROPIC_API_KEY": "s3cret"}}


@pytest.mark.parametrize("answer", [{}, {"settings_applied": False}])
async def test_connecting_fails_when_the_cli_does_not_take_them(answer: dict[str, Any]) -> None:
    transport = _InitializeTransport(answer)
    client = ClaudeSDKClient(_options(), transport=transport)
    with pytest.raises(CLIConnectionError, match="settings_delivery"):
        await client.connect()
    await client.disconnect()


async def test_argv_delivery_sends_none_in_initialize() -> None:
    options = _options()
    options.settings_delivery = "argv"
    transport = _InitializeTransport({})
    client = ClaudeSDKClient(options, transport=transport)
    await client.connect()
    await client.disconnect()
    assert "settings" not in _initialize_request(transport)
