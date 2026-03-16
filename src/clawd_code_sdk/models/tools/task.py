"""Task (Agent) tool descriptor."""

from __future__ import annotations

from typing import ClassVar, Literal

from mcp.types import ToolAnnotations
from pydantic import Field

from clawd_code_sdk.models.input_types import AgentInput
from clawd_code_sdk.models.output_types import AgentOutput
from clawd_code_sdk.models.tools.base import BaseClaudeCodeTool


class TaskTool(BaseClaudeCodeTool):
    """Descriptor for the Task tool. Launches a new agent for complex tasks."""

    kind: Literal["task"] = Field("task", init=False)

    tool_name: ClassVar = "Task"
    description: ClassVar = "Launches a new agent to handle complex, multi-step tasks."
    input_type: ClassVar = AgentInput
    output_type: ClassVar = AgentOutput

    def get_mcp_annotations(self) -> ToolAnnotations:
        return ToolAnnotations(
            title="Task",
            readOnlyHint=False,
            destructiveHint=False,
            idempotentHint=False,
            openWorldHint=False,
        )
