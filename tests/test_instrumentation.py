"""Logfire spans from ClaudeSDKClient.receive_response_instrumented()."""

import json
from typing import TYPE_CHECKING, Any

import anyio

from clawd_code_sdk import ClaudeSDKClient
from clawd_code_sdk._internal.transport import Transport
from clawd_code_sdk.models import ClaudeAgentOptions, ResultMessage


if TYPE_CHECKING:
    from collections.abc import AsyncIterator

    from logfire.testing import CaptureLogfire


BASE = {"session_id": "s1"}
TURN = [
    {
        **BASE,
        "type": "assistant",
        "uuid": "a1",
        "message": {
            "model": "claude-x",
            "id": "m1",
            "role": "assistant",
            "content": [{"type": "tool_use", "id": "c1", "name": "Read", "input": {"p": 1}}],
        },
    },
    {
        **BASE,
        "type": "user",
        "uuid": "u2",
        "message": {
            "role": "user",
            "content": [{"type": "tool_result", "tool_use_id": "c1", "content": "ok"}],
        },
    },
    {
        **BASE,
        "type": "assistant",
        "uuid": "a2",
        "message": {
            "model": "claude-x",
            "id": "m2",
            "role": "assistant",
            "content": [{"type": "text", "text": "done"}],
        },
    },
    {
        **BASE,
        "type": "result",
        "subtype": "success",
        "uuid": "r1",
        "duration_ms": 1,
        "duration_api_ms": 1,
        "is_error": False,
        "num_turns": 2,
        "total_cost_usd": 0.01,
        "stop_reason": "end_turn",
        "usage": {"input_tokens": 3, "output_tokens": 4, "service_tier": "standard"},
    },
    {**BASE, "type": "system", "subtype": "session_state_changed", "state": "idle", "uuid": "i1"},
]


class _TurnTransport(Transport):
    """Answers control requests and plays one turn after the prompt."""

    def __init__(self) -> None:
        self._send, self._receive = anyio.create_memory_object_stream[dict[str, Any]](20)

    async def connect(self) -> None:
        pass

    async def write(self, data: str) -> None:
        for line in data.splitlines():
            message = json.loads(line)
            if message.get("type") == "control_request":
                response = {"subtype": "success", "request_id": message["request_id"]}
                await self._send.send({"type": "control_response", "response": response})
            elif message.get("type") == "user":
                for frame in TURN:
                    await self._send.send(frame)

    async def read_messages(self) -> AsyncIterator[dict[str, Any]]:
        async for message in self._receive:
            yield message

    async def close(self) -> None:
        self._send.close()

    async def end_input(self) -> None:
        pass


async def test_spans_for_agent_chats_and_tools(capfire: CaptureLogfire) -> None:
    client = ClaudeSDKClient(
        ClaudeAgentOptions(system_prompt="Be brief."), transport=_TurnTransport()
    )
    await client.connect()
    await client.query("hello")
    messages = [m async for m in client.receive_response_instrumented()]
    await client.disconnect()

    assert any(isinstance(m, ResultMessage) for m in messages)
    spans = {s["name"]: s for s in capfire.exporter.exported_spans_as_dict()}
    assert sorted(spans) == ["chat claude-x", "execute_tool Read", "invoke_agent"]
    agent = spans["invoke_agent"]["attributes"]
    assert agent["gen_ai.usage.input_tokens"] == 3
    assert agent["gen_ai.usage.output_tokens"] == 4
    assert agent["gen_ai.response.model"] == "claude-x"
    assert spans["execute_tool Read"]["attributes"]["gen_ai.tool.call.id"] == "c1"
