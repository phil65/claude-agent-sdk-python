"""ListMcpResources tool descriptor."""

from __future__ import annotations

from typing import Any, ClassVar, Literal

from mcp.types import ToolAnnotations
from pydantic import Field

from clawd_code_sdk.models.input_types import ListMcpResourcesInput
from clawd_code_sdk.models.output_types import ListMcpResourcesOutput
from clawd_code_sdk.models.tools._schema import schema_for
from clawd_code_sdk.models.tools.base import BaseClaudeCodeTool


class ListMcpResourcesTool(BaseClaudeCodeTool[ListMcpResourcesInput, ListMcpResourcesOutput]):
    """Descriptor for the ListMcpResources tool. Lists available MCP resources."""

    kind: Literal["list_mcp_resources"] = Field("list_mcp_resources", init=False)

    tool_name: ClassVar = "ListMcpResources"
    description: ClassVar = "Lists available MCP resources."

    @property
    def input_schema(self) -> dict[str, Any]:
        return schema_for(ListMcpResourcesInput)

    @property
    def output_schema(self) -> dict[str, Any]:
        return schema_for(ListMcpResourcesOutput)

    def get_mcp_annotations(self) -> ToolAnnotations:
        return ToolAnnotations(
            title="List MCP Resources",
            readOnlyHint=True,
            destructiveHint=False,
            idempotentHint=True,
            openWorldHint=False,
        )
