"""Task (Agent) tool descriptor."""

from __future__ import annotations

from typing import ClassVar, Literal

from mcp.types import ToolAnnotations
from pydantic import Field

from clawd_code_sdk.models.base import ToolName
from clawd_code_sdk.models.input_types import AgentInput
from clawd_code_sdk.models.output_types import AgentOutput
from clawd_code_sdk.models.tools.base import BaseClaudeCodeTool


class TaskTool(BaseClaudeCodeTool):
    """Descriptor for the Task tool. Launches a new agent for complex tasks."""

    kind: Literal["task"] = Field("task", init=False)

    tool_name: ClassVar[ToolName] = "Task"
    description: ClassVar[str] = "Launches a new agent to handle complex, multi-step tasks."
    input_type: ClassVar[type[AgentInput]] = AgentInput
    output_type: ClassVar[type[AgentOutput]] = AgentOutput

    def get_mcp_annotations(self) -> ToolAnnotations:
        return ToolAnnotations(
            title="Task",
            readOnlyHint=False,
            destructiveHint=False,
            idempotentHint=False,
            openWorldHint=False,
        )
