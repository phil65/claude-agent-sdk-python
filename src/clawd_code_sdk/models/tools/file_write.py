"""Write tool descriptor."""

from __future__ import annotations

from typing import ClassVar, Literal

from mcp.types import ToolAnnotations
from pydantic import Field

from clawd_code_sdk.models.base import ToolName
from clawd_code_sdk.models.input_types import FileWriteInput
from clawd_code_sdk.models.output_types import WriteOutput
from clawd_code_sdk.models.tools.base import BaseClaudeCodeTool


class FileWriteTool(BaseClaudeCodeTool):
    """Descriptor for the Write tool. Writes a file to the local filesystem."""

    kind: Literal["file_write"] = Field("file_write", init=False)

    tool_name: ClassVar[ToolName] = "Write"
    description: ClassVar[str] = "Writes a file to the local filesystem."
    input_type: ClassVar[type[FileWriteInput]] = FileWriteInput
    output_type: ClassVar[type[WriteOutput]] = WriteOutput

    def get_mcp_annotations(self) -> ToolAnnotations:
        return ToolAnnotations(
            title="Write",
            readOnlyHint=False,
            destructiveHint=True,
            idempotentHint=False,
            openWorldHint=False,
        )
