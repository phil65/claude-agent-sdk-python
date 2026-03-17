"""Edit tool descriptor."""

from __future__ import annotations

from typing import Any, ClassVar, Literal

from mcp.types import ToolAnnotations
from pydantic import Field

from clawd_code_sdk.models.input_types import FileEditInput
from clawd_code_sdk.models.output_types import EditOutput
from clawd_code_sdk.models.tools._schema import schema_for
from clawd_code_sdk.models.tools.base import BaseClaudeCodeTool


class FileEditTool(BaseClaudeCodeTool[FileEditInput, EditOutput]):
    """Descriptor for the Edit tool. Performs exact string replacements in files."""

    kind: Literal["file_edit"] = Field("file_edit", init=False)

    tool_name: ClassVar = "Edit"
    description: ClassVar = "Performs exact string replacements in files."

    @property
    def input_schema(self) -> dict[str, Any]:
        return schema_for(FileEditInput)

    @property
    def output_schema(self) -> dict[str, Any]:
        return schema_for(EditOutput)

    def get_mcp_annotations(self) -> ToolAnnotations:
        return ToolAnnotations(
            title="Edit",
            readOnlyHint=False,
            destructiveHint=True,
            idempotentHint=False,
            openWorldHint=False,
        )
