"""ExitWorktree tool descriptor."""

from __future__ import annotations

from typing import Any, ClassVar, Literal

from mcp.types import ToolAnnotations
from pydantic import Field

from clawd_code_sdk.models.input_types import ExitWorktreeInput
from clawd_code_sdk.models.output_types import ExitWorktreeOutput
from clawd_code_sdk.models.tools._schema import schema_for
from clawd_code_sdk.models.tools.base import BaseClaudeCodeTool


class ExitWorktreeTool(BaseClaudeCodeTool[ExitWorktreeInput, ExitWorktreeOutput]):
    """Descriptor for the ExitWorktree tool. Exits and optionally removes a worktree."""

    kind: Literal["exit_worktree"] = Field("exit_worktree", init=False)

    tool_name: ClassVar = "ExitWorktree"
    description: ClassVar = "Exits and optionally removes a git worktree."

    @property
    def input_schema(self) -> dict[str, Any]:
        return schema_for(ExitWorktreeInput)

    @property
    def output_schema(self) -> dict[str, Any]:
        return schema_for(ExitWorktreeOutput)

    def get_mcp_annotations(self) -> ToolAnnotations:
        return ToolAnnotations(
            title="Exit Worktree",
            readOnlyHint=False,
            destructiveHint=True,
            idempotentHint=False,
            openWorldHint=False,
        )
