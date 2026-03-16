"""ListMcpResources tool descriptor."""

from __future__ import annotations

from typing import ClassVar, Literal

from mcp.types import ToolAnnotations
from pydantic import Field

from clawd_code_sdk.models.base import ToolName
from clawd_code_sdk.models.input_types import ListMcpResourcesInput
from clawd_code_sdk.models.output_types import ListMcpResourcesOutput
from clawd_code_sdk.models.tools.base import BaseClaudeCodeTool


class ListMcpResourcesTool(BaseClaudeCodeTool):
    """Descriptor for the ListMcpResources tool. Lists available MCP resources."""

    kind: Literal["list_mcp_resources"] = Field("list_mcp_resources", init=False)

    tool_name: ClassVar[ToolName] = "ListMcpResources"
    description: ClassVar[str] = "Lists available MCP resources."
    input_type: ClassVar[type[ListMcpResourcesInput]] = ListMcpResourcesInput
    output_type: ClassVar[type[ListMcpResourcesOutput]] = ListMcpResourcesOutput

    def get_mcp_annotations(self) -> ToolAnnotations:
        return ToolAnnotations(
            title="List MCP Resources",
            readOnlyHint=True,
            destructiveHint=False,
            idempotentHint=True,
            openWorldHint=False,
        )
