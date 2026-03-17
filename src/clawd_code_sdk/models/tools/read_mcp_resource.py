"""ReadMcpResource tool descriptor."""

from __future__ import annotations

from typing import Any, ClassVar, Literal

from mcp.types import ToolAnnotations
from pydantic import Field

from clawd_code_sdk.models.input_types import ReadMcpResourceInput
from clawd_code_sdk.models.output_types import ReadMcpResourceOutput
from clawd_code_sdk.models.tools._schema import schema_for
from clawd_code_sdk.models.tools.base import BaseClaudeCodeTool


class ReadMcpResourceTool(BaseClaudeCodeTool[ReadMcpResourceInput, ReadMcpResourceOutput]):
    """Descriptor for the ReadMcpResource tool. Reads a specific MCP resource."""

    kind: Literal["read_mcp_resource"] = Field("read_mcp_resource", init=False)

    tool_name: ClassVar = "ReadMcpResource"
    description: ClassVar = "Reads a specific MCP resource from a server."

    @property
    def input_schema(self) -> dict[str, Any]:
        return schema_for(ReadMcpResourceInput)

    @property
    def output_schema(self) -> dict[str, Any]:
        return schema_for(ReadMcpResourceOutput)

    def get_mcp_annotations(self) -> ToolAnnotations:
        return ToolAnnotations(
            title="Read MCP Resource",
            readOnlyHint=True,
            destructiveHint=False,
            idempotentHint=True,
            openWorldHint=False,
        )
