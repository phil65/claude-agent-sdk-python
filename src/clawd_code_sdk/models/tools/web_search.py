"""WebSearch tool descriptor."""

from __future__ import annotations

from typing import Any, ClassVar, Literal

from mcp.types import ToolAnnotations
from pydantic import Field

from clawd_code_sdk.models.input_types import WebSearchInput
from clawd_code_sdk.models.output_types import WebSearchOutput
from clawd_code_sdk.models.tools._schema import schema_for
from clawd_code_sdk.models.tools.base import BaseClaudeCodeTool


class WebSearchTool(BaseClaudeCodeTool[WebSearchInput, WebSearchOutput]):
    """Descriptor for the WebSearch tool. Searches the web for information."""

    kind: Literal["web_search"] = Field("web_search", init=False)

    tool_name: ClassVar = "WebSearch"
    description: ClassVar = "Searches the web and returns formatted results."

    @property
    def input_schema(self) -> dict[str, Any]:
        return schema_for(WebSearchInput)

    @property
    def output_schema(self) -> dict[str, Any]:
        return schema_for(WebSearchOutput)

    def get_mcp_annotations(self) -> ToolAnnotations:
        return ToolAnnotations(
            title="Web Search",
            readOnlyHint=True,
            destructiveHint=False,
            idempotentHint=True,
            openWorldHint=True,
        )
