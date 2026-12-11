"""How system_prompt / include_builtin_system_prompt reach the initialize request."""

import json
from typing import TYPE_CHECKING, Any

import anyio
import pytest

from clawd_code_sdk import ClaudeSDKClient
from clawd_code_sdk._internal.transport import Transport
from clawd_code_sdk.models import ClaudeAgentOptions


if TYPE_CHECKING:
    from collections.abc import AsyncIterator


class _InitializeTransport(Transport):
    """Answers every control request with success and records what was sent."""

    def __init__(self) -> None:
        self.sent: list[dict[str, Any]] = []
        self._send, self._receive = anyio.create_memory_object_stream[dict[str, Any]](10)

    async def connect(self) -> None:
        pass

    async def write(self, data: str) -> None:
        message = json.loads(data)
        self.sent.append(message)
        if message.get("type") == "control_request":
            response = {"subtype": "success", "request_id": message["request_id"], "response": {}}
            await self._send.send({"type": "control_response", "response": response})

    async def read_messages(self) -> AsyncIterator[dict[str, Any]]:
        async for message in self._receive:
            yield message

    async def close(self) -> None:
        self._send.close()

    async def end_input(self) -> None:
        pass


@pytest.mark.parametrize(
    ("system_prompt", "builtin", "expected"),
    [
        (None, True, {}),
        (None, False, {"systemPrompt": [""]}),
        ("Be brief.", True, {"appendSystemPrompt": "Be brief."}),
        (["One.", "Two."], True, {"appendSystemPrompt": "One.\nTwo."}),
        ("Be brief.", False, {"systemPrompt": ["Be brief."]}),
        (["One.", "Two."], False, {"systemPrompt": ["One.", "Two."]}),
    ],
)
async def test_system_prompt_mapping(
    system_prompt: str | list[str] | None, builtin: bool, expected: dict[str, Any]
) -> None:
    options = ClaudeAgentOptions(system_prompt=system_prompt, include_builtin_system_prompt=builtin)
    transport = _InitializeTransport()
    client = ClaudeSDKClient(options, transport=transport)
    await client.connect()
    await client.disconnect()
    [initialize] = [m for m in transport.sent if m.get("type") == "control_request"]
    request = initialize["request"]
    found = {k: request[k] for k in ("systemPrompt", "appendSystemPrompt") if k in request}
    assert found == expected
