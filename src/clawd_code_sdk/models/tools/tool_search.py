"""ToolSearch tool descriptor."""

from __future__ import annotations

from typing import ClassVar, Literal

from mcp.types import ToolAnnotations
from pydantic import Field

from clawd_code_sdk.models.base import ToolName
from clawd_code_sdk.models.input_types import ToolSearchInput
from clawd_code_sdk.models.output_types import ToolSearchOutput
from clawd_code_sdk.models.tools.base import BaseClaudeCodeTool


class ToolSearchTool(BaseClaudeCodeTool):
    """Descriptor for the ToolSearch tool. Searches for and selects tools."""

    kind: Literal["tool_search"] = Field("tool_search", init=False)

    tool_name: ClassVar[ToolName] = "ToolSearch"
    description: ClassVar[str] = "Searches for and selects tools by name or query."
    input_type: ClassVar[type[ToolSearchInput]] = ToolSearchInput
    output_type: ClassVar[type[ToolSearchOutput]] = ToolSearchOutput

    def get_mcp_annotations(self) -> ToolAnnotations:
        return ToolAnnotations(
            title="Tool Search",
            readOnlyHint=True,
            destructiveHint=False,
            idempotentHint=True,
            openWorldHint=False,
        )
