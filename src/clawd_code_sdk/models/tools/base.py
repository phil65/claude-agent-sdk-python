"""Base class for Claude Code tool descriptors."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, ClassVar, Literal, TypeVar

from pydantic import BaseModel, ConfigDict


if TYPE_CHECKING:
    from mcp.types import Tool, ToolAnnotations

InputT = TypeVar("InputT")
OutputT = TypeVar("OutputT")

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


class BaseClaudeCodeTool[InputT, OutputT](BaseModel):
    """Base descriptor for a Claude Code built-in tool.

    Each subclass represents a single Claude Code tool, combining:
    - A pydantic-ai-style ``kind`` discriminator for serialization/union dispatch
    - The wire-format tool name
    - Input/output JSON Schemas (via properties)
    - Optional per-tool configuration type
    - MCP annotations for UI hints and permission decisions

    Generic parameters:
    - ``InputT``: The tool's input TypedDict type.
    - ``OutputT``: The tool's output TypedDict type.
    """

    model_config = ConfigDict(frozen=True)

    tool_name: ClassVar[str]
    """The Claude Code tool name as it appears on the wire."""

    description: ClassVar[str]
    """Human-readable description of what the tool does."""

    config_type: ClassVar[type[Any] | None] = None
    """Optional dataclass for per-tool configuration."""

    @property
    def input_schema(self) -> dict[str, Any]:
        """JSON Schema for the tool's input parameters."""
        raise NotImplementedError

    @property
    def output_schema(self) -> dict[str, Any]:
        """JSON Schema for the tool's output."""
        raise NotImplementedError

    def get_mcp_annotations(self) -> ToolAnnotations:
        """Return MCP tool annotations with hints for UI / permission decisions."""
        from mcp.types import ToolAnnotations

        return ToolAnnotations(title=self.tool_name)

    def to_mcp_tool(self) -> Tool:
        """Convert to an MCP Tool object."""
        from mcp.types import Tool

        return Tool(
            name=self.tool_name,
            description=self.description,
            inputSchema=self.input_schema,
            annotations=self.get_mcp_annotations(),
        )
