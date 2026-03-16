"""ExitWorktree tool descriptor."""

from __future__ import annotations

from typing import ClassVar, Literal

from mcp.types import ToolAnnotations
from pydantic import Field

from clawd_code_sdk.models.base import ToolName
from clawd_code_sdk.models.input_types import ExitWorktreeInput
from clawd_code_sdk.models.output_types import ExitWorktreeOutput
from clawd_code_sdk.models.tools.base import BaseClaudeCodeTool


class ExitWorktreeTool(BaseClaudeCodeTool):
    """Descriptor for the ExitWorktree tool. Exits and optionally removes a worktree."""

    kind: Literal["exit_worktree"] = Field("exit_worktree", init=False)

    tool_name: ClassVar[ToolName] = "ExitWorktree"
    description: ClassVar[str] = "Exits and optionally removes a git worktree."
    input_type: ClassVar[type[ExitWorktreeInput]] = ExitWorktreeInput
    output_type: ClassVar[type[ExitWorktreeOutput]] = ExitWorktreeOutput

    def get_mcp_annotations(self) -> ToolAnnotations:
        return ToolAnnotations(
            title="Exit Worktree",
            readOnlyHint=False,
            destructiveHint=True,
            idempotentHint=False,
            openWorldHint=False,
        )
