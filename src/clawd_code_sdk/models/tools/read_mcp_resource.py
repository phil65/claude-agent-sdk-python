"""ReadMcpResource tool descriptor."""

from __future__ import annotations

from typing import ClassVar, Literal

from mcp.types import ToolAnnotations
from pydantic import Field

from clawd_code_sdk.models.input_types import ReadMcpResourceInput
from clawd_code_sdk.models.output_types import ReadMcpResourceOutput
from clawd_code_sdk.models.tools.base import BaseClaudeCodeTool


class ReadMcpResourceTool(BaseClaudeCodeTool):
    """Descriptor for the ReadMcpResource tool. Reads a specific MCP resource."""

    kind: Literal["read_mcp_resource"] = Field("read_mcp_resource", init=False)

    tool_name: ClassVar = "ReadMcpResource"
    description: ClassVar = "Reads a specific MCP resource from a server."
    input_type: ClassVar = ReadMcpResourceInput
    output_type: ClassVar = ReadMcpResourceOutput

    def get_mcp_annotations(self) -> ToolAnnotations:
        return ToolAnnotations(
            title="Read MCP Resource",
            readOnlyHint=True,
            destructiveHint=False,
            idempotentHint=True,
            openWorldHint=False,
        )
