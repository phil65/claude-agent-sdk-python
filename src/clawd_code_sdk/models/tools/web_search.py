"""WebSearch tool descriptor."""

from __future__ import annotations

from typing import ClassVar, Literal

from mcp.types import ToolAnnotations
from pydantic import Field

from clawd_code_sdk.models.base import ToolName
from clawd_code_sdk.models.input_types import WebSearchInput
from clawd_code_sdk.models.output_types import WebSearchOutput
from clawd_code_sdk.models.tools.base import BaseClaudeCodeTool


class WebSearchTool(BaseClaudeCodeTool):
    """Descriptor for the WebSearch tool. Searches the web for information."""

    kind: Literal["web_search"] = Field("web_search", init=False)

    tool_name: ClassVar[ToolName] = "WebSearch"
    description: ClassVar[str] = "Searches the web and returns formatted results."
    input_type: ClassVar[type[WebSearchInput]] = WebSearchInput
    output_type: ClassVar[type[WebSearchOutput]] = WebSearchOutput

    def get_mcp_annotations(self) -> ToolAnnotations:
        return ToolAnnotations(
            title="Web Search",
            readOnlyHint=True,
            destructiveHint=False,
            idempotentHint=True,
            openWorldHint=True,
        )
