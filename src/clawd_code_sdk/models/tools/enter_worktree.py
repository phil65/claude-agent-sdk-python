"""EnterWorktree tool descriptor."""

from __future__ import annotations

from typing import ClassVar, Literal

from mcp.types import ToolAnnotations
from pydantic import Field

from clawd_code_sdk.models.input_types import EnterWorktreeInput
from clawd_code_sdk.models.output_types import EnterWorktreeOutput
from clawd_code_sdk.models.tools.base import BaseClaudeCodeTool


class EnterWorktreeTool(BaseClaudeCodeTool):
    """Descriptor for the EnterWorktree tool. Creates a git worktree."""

    kind: Literal["enter_worktree"] = Field("enter_worktree", init=False)

    tool_name: ClassVar = "EnterWorktree"
    description: ClassVar = "Creates a new git worktree for isolated work."
    input_type: ClassVar = EnterWorktreeInput
    output_type: ClassVar = EnterWorktreeOutput

    def get_mcp_annotations(self) -> ToolAnnotations:
        return ToolAnnotations(
            title="Enter Worktree",
            readOnlyHint=False,
            destructiveHint=False,
            idempotentHint=False,
            openWorldHint=False,
        )
