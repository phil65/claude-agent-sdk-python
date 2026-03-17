"""TodoWrite tool descriptor."""

from __future__ import annotations

from typing import Any, ClassVar, Literal

from mcp.types import ToolAnnotations
from pydantic import Field

from clawd_code_sdk.models.input_types import TodoWriteInput
from clawd_code_sdk.models.output_types import TodoWriteOutput
from clawd_code_sdk.models.tools._schema import schema_for
from clawd_code_sdk.models.tools.base import BaseClaudeCodeTool


class TodoWriteTool(BaseClaudeCodeTool[TodoWriteInput, TodoWriteOutput]):
    """Descriptor for the TodoWrite tool. Creates and manages a structured task list."""

    kind: Literal["todo_write"] = Field("todo_write", init=False)

    tool_name: ClassVar = "TodoWrite"
    description: ClassVar = "Creates and manages a structured task list."

    @property
    def input_schema(self) -> dict[str, Any]:
        return schema_for(TodoWriteInput)

    @property
    def output_schema(self) -> dict[str, Any]:
        return schema_for(TodoWriteOutput)

    def get_mcp_annotations(self) -> ToolAnnotations:
        return ToolAnnotations(
            title="Todo Write",
            readOnlyHint=False,
            destructiveHint=False,
            idempotentHint=False,
            openWorldHint=False,
        )
