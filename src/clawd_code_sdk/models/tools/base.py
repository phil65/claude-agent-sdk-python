"""Base class for Claude Code tool descriptors."""

from __future__ import annotations

from typing import Any, ClassVar

from mcp.types import ToolAnnotations
from pydantic import BaseModel, ConfigDict

from clawd_code_sdk.models.base import ToolName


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

    kind: str
    """pydantic-ai-style tool kind discriminator."""

    tool_name: ClassVar[ToolName]
    """The Claude Code tool name as it appears on the wire."""

    description: ClassVar[str]
    """Human-readable description of what the tool does."""

    input_type: ClassVar[type[Any]]
    """TypedDict describing the tool's input schema."""

    output_type: ClassVar[type[Any]]
    """TypedDict describing the tool's output schema."""

    config_type: ClassVar[type[Any] | None] = None
    """Optional dataclass for per-tool configuration."""

    def get_mcp_annotations(self) -> ToolAnnotations:
        """Return MCP tool annotations with hints for UI / permission decisions."""
        return ToolAnnotations(title=self.tool_name)

    def to_mcp_tool(self) -> Any:
        """Convert to an MCP Tool object."""
        from mcp.types import Tool

        from clawd_code_sdk.models.tools._schema import input_schema_for

        return Tool(
            name=self.tool_name,
            description=self.description,
            inputSchema=input_schema_for(self.input_type),
            annotations=self.get_mcp_annotations(),
        )
