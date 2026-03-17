"""Read tool descriptor."""

from __future__ import annotations

from typing import Any, ClassVar, Literal

from mcp.types import ToolAnnotations
from pydantic import Field

from clawd_code_sdk.models.input_types import FileReadInput
from clawd_code_sdk.models.output_types import ReadOutput
from clawd_code_sdk.models.tools._schema import schema_for
from clawd_code_sdk.models.tools.base import BaseClaudeCodeTool


class FileReadTool(BaseClaudeCodeTool[FileReadInput, ReadOutput]):
    """Descriptor for the Read tool. Reads files including text, images, PDFs."""

    kind: Literal["file_read"] = Field("file_read", init=False)

    tool_name: ClassVar = "Read"
    description: ClassVar = "Reads files including text, images, PDFs, and notebooks."

    @property
    def input_schema(self) -> dict[str, Any]:
        return schema_for(FileReadInput)

    @property
    def output_schema(self) -> dict[str, Any]:
        return schema_for(ReadOutput)

    def get_mcp_annotations(self) -> ToolAnnotations:
        return ToolAnnotations(
            title="Read",
            readOnlyHint=True,
            destructiveHint=False,
            idempotentHint=True,
            openWorldHint=False,
        )
