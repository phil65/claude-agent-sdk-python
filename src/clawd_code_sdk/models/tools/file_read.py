"""Read tool descriptor."""

from __future__ import annotations

from typing import ClassVar, Literal

from mcp.types import ToolAnnotations
from pydantic import Field

from clawd_code_sdk.models.base import ToolName
from clawd_code_sdk.models.input_types import FileReadInput
from clawd_code_sdk.models.output_types import ReadOutput
from clawd_code_sdk.models.tools.base import BaseClaudeCodeTool


class FileReadTool(BaseClaudeCodeTool):
    """Descriptor for the Read tool. Reads files including text, images, PDFs."""

    kind: Literal["file_read"] = Field("file_read", init=False)

    tool_name: ClassVar[ToolName] = "Read"
    description: ClassVar[str] = "Reads files including text, images, PDFs, and notebooks."
    input_type: ClassVar[type[FileReadInput]] = FileReadInput
    output_type: ClassVar[type[ReadOutput]] = ReadOutput

    def get_mcp_annotations(self) -> ToolAnnotations:
        return ToolAnnotations(
            title="Read",
            readOnlyHint=True,
            destructiveHint=False,
            idempotentHint=True,
            openWorldHint=False,
        )
