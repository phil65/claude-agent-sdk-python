"""ToolSearch tool descriptor."""

from __future__ import annotations

from typing import Any, ClassVar, Literal

from mcp.types import ToolAnnotations
from pydantic import Field

from clawd_code_sdk.models.input_types import ToolSearchInput
from clawd_code_sdk.models.output_types import ToolSearchOutput
from clawd_code_sdk.models.tools._schema import schema_for
from clawd_code_sdk.models.tools.base import BaseClaudeCodeTool


class ToolSearchTool(BaseClaudeCodeTool[ToolSearchInput, ToolSearchOutput]):
    """Descriptor for the ToolSearch tool. Searches for and selects tools."""

    kind: Literal["tool_search"] = Field("tool_search", init=False)

    tool_name: ClassVar = "ToolSearch"
    description: ClassVar = "Searches for and selects tools by name or query."

    @property
    def input_schema(self) -> dict[str, Any]:
        return schema_for(ToolSearchInput)

    @property
    def output_schema(self) -> dict[str, Any]:
        return schema_for(ToolSearchOutput)

    def get_mcp_annotations(self) -> ToolAnnotations:
        return ToolAnnotations(
            title="Tool Search",
            readOnlyHint=True,
            destructiveHint=False,
            idempotentHint=True,
            openWorldHint=False,
        )
