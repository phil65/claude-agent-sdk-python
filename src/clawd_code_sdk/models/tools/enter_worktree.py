"""EnterWorktree tool descriptor."""

from __future__ import annotations

from typing import Any, ClassVar, Literal

from mcp.types import ToolAnnotations
from pydantic import Field

from clawd_code_sdk.models.input_types import EnterWorktreeInput
from clawd_code_sdk.models.output_types import EnterWorktreeOutput
from clawd_code_sdk.models.tools._schema import schema_for
from clawd_code_sdk.models.tools.base import BaseClaudeCodeTool


class EnterWorktreeTool(BaseClaudeCodeTool[EnterWorktreeInput, EnterWorktreeOutput]):
    """Descriptor for the EnterWorktree tool. Creates a git worktree."""

    kind: Literal["enter_worktree"] = Field("enter_worktree", init=False)

    tool_name: ClassVar = "EnterWorktree"
    description: ClassVar = "Creates a new git worktree for isolated work."

    @property
    def input_schema(self) -> dict[str, Any]:
        return schema_for(EnterWorktreeInput)

    @property
    def output_schema(self) -> dict[str, Any]:
        return schema_for(EnterWorktreeOutput)

    def get_mcp_annotations(self) -> ToolAnnotations:
        return ToolAnnotations(
            title="Enter Worktree",
            readOnlyHint=False,
            destructiveHint=False,
            idempotentHint=False,
            openWorldHint=False,
        )
