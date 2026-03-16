"""Base class for Claude Code tool descriptors."""

from __future__ import annotations

from typing import TYPE_CHECKING, ClassVar, Literal

from pydantic import BaseModel, ConfigDict

from clawd_code_sdk.models.input_types import ToolInput
from clawd_code_sdk.models.output_types import ToolUseResult


if TYPE_CHECKING:
    from mcp.types import Tool, ToolAnnotations


ClaudeCodeToolKind = Literal[
    "ask_user_question",
    "bash",
    "bash_output",
    "enter_plan_mode",
    "enter_worktree",
    "exit_plan_mode",
    "exit_worktree",
    "file_edit",
    "file_read",
    "file_write",
    "glob",
    "grep",
    "kill_bash",
    "list_mcp_resources",
    "notebook_edit",
    "read_mcp_resource",
    "skill",
    "task",
    "todo_write",
    "tool_search",
    "web_fetch",
    "web_search",
]


class BaseClaudeCodeTool(BaseModel):
    """Base descriptor for a Claude Code built-in tool.

    Each subclass represents a single Claude Code tool, combining:
    - A pydantic-ai-style ``kind`` discriminator for serialization/union dispatch
    - The wire-format tool name
    - Input/output TypedDict types
    - Optional per-tool configuration type
    - MCP annotations for UI hints and permission decisions
    """

    model_config = ConfigDict(frozen=True)

    tool_name: ClassVar[str]
    """The Claude Code tool name as it appears on the wire."""

    description: ClassVar[str]
    """Human-readable description of what the tool does."""

    input_type: ClassVar[type[ToolInput]]
    """TypedDict describing the tool's input schema."""

    output_type: ClassVar[type[ToolUseResult]]
    """TypedDict describing the tool's output schema."""

    config_type: ClassVar[type | None] = None
    """Optional dataclass for per-tool configuration."""

    def get_mcp_annotations(self) -> ToolAnnotations:
        """Return MCP tool annotations with hints for UI / permission decisions."""
        from mcp.types import ToolAnnotations

        return ToolAnnotations(title=self.tool_name)

    def to_mcp_tool(self) -> Tool:
        """Convert to an MCP Tool object."""
        from mcp.types import Tool

        from clawd_code_sdk.models.tools._schema import input_schema_for

        return Tool(
            name=self.tool_name,
            description=self.description,
            inputSchema=input_schema_for(self.input_type),
            annotations=self.get_mcp_annotations(),
        )
