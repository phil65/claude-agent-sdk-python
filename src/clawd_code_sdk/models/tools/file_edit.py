"""Edit tool descriptor."""

from __future__ import annotations

from typing import ClassVar, Literal

from mcp.types import ToolAnnotations
from pydantic import Field

from clawd_code_sdk.models.input_types import FileEditInput
from clawd_code_sdk.models.output_types import EditOutput
from clawd_code_sdk.models.tools.base import BaseClaudeCodeTool


class FileEditTool(BaseClaudeCodeTool):
    """Descriptor for the Edit tool. Performs exact string replacements in files."""

    kind: Literal["file_edit"] = Field("file_edit", init=False)

    tool_name: ClassVar = "Edit"
    description: ClassVar = "Performs exact string replacements in files."
    input_type: ClassVar = FileEditInput
    output_type: ClassVar = EditOutput

    def get_mcp_annotations(self) -> ToolAnnotations:
        return ToolAnnotations(
            title="Edit",
            readOnlyHint=False,
            destructiveHint=True,
            idempotentHint=False,
            openWorldHint=False,
        )
