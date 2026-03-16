"""TodoWrite tool descriptor."""

from __future__ import annotations

from typing import ClassVar, Literal

from mcp.types import ToolAnnotations
from pydantic import Field

from clawd_code_sdk.models.base import ToolName
from clawd_code_sdk.models.input_types import TodoWriteInput
from clawd_code_sdk.models.output_types import TodoWriteOutput
from clawd_code_sdk.models.tools.base import BaseClaudeCodeTool


class TodoWriteTool(BaseClaudeCodeTool):
    """Descriptor for the TodoWrite tool. Creates and manages a structured task list."""

    kind: Literal["todo_write"] = Field("todo_write", init=False)

    tool_name: ClassVar[ToolName] = "TodoWrite"
    description: ClassVar[str] = "Creates and manages a structured task list."
    input_type: ClassVar[type[TodoWriteInput]] = TodoWriteInput
    output_type: ClassVar[type[TodoWriteOutput]] = TodoWriteOutput

    def get_mcp_annotations(self) -> ToolAnnotations:
        return ToolAnnotations(
            title="Todo Write",
            readOnlyHint=False,
            destructiveHint=False,
            idempotentHint=False,
            openWorldHint=False,
        )
