"""Write tool descriptor."""

from __future__ import annotations

from typing import Any, ClassVar, Literal

from mcp.types import ToolAnnotations
from pydantic import Field

from clawd_code_sdk.models.input_types import FileWriteInput
from clawd_code_sdk.models.output_types import WriteOutput
from clawd_code_sdk.models.tools._schema import schema_for
from clawd_code_sdk.models.tools.base import BaseClaudeCodeTool


class FileWriteTool(BaseClaudeCodeTool[FileWriteInput, WriteOutput]):
    """Descriptor for the Write tool. Writes a file to the local filesystem."""

    kind: Literal["file_write"] = Field("file_write", init=False)

    tool_name: ClassVar = "Write"
    description: ClassVar = "Writes a file to the local filesystem."

    @property
    def input_schema(self) -> dict[str, Any]:
        return schema_for(FileWriteInput)

    @property
    def output_schema(self) -> dict[str, Any]:
        return schema_for(WriteOutput)

    def get_mcp_annotations(self) -> ToolAnnotations:
        return ToolAnnotations(
            title="Write",
            readOnlyHint=False,
            destructiveHint=True,
            idempotentHint=False,
            openWorldHint=False,
        )
