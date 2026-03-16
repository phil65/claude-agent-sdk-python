"""WebFetch tool descriptor."""

from __future__ import annotations

from typing import ClassVar, Literal

from mcp.types import ToolAnnotations
from pydantic import Field

from clawd_code_sdk.models.base import ToolName
from clawd_code_sdk.models.input_types import WebFetchInput
from clawd_code_sdk.models.output_types import WebFetchOutput
from clawd_code_sdk.models.tools.base import BaseClaudeCodeTool


class WebFetchTool(BaseClaudeCodeTool):
    """Descriptor for the WebFetch tool. Fetches and processes web content."""

    kind: Literal["web_fetch"] = Field("web_fetch", init=False)

    tool_name: ClassVar[ToolName] = "WebFetch"
    description: ClassVar[str] = "Fetches content from a URL and processes it with AI."
    input_type: ClassVar[type[WebFetchInput]] = WebFetchInput
    output_type: ClassVar[type[WebFetchOutput]] = WebFetchOutput

    def get_mcp_annotations(self) -> ToolAnnotations:
        return ToolAnnotations(
            title="Web Fetch",
            readOnlyHint=True,
            destructiveHint=False,
            idempotentHint=True,
            openWorldHint=True,
        )
