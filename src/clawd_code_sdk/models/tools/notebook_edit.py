"""NotebookEdit tool descriptor."""

from __future__ import annotations

from typing import Any, ClassVar, Literal

from mcp.types import ToolAnnotations
from pydantic import Field

from clawd_code_sdk.models.input_types import NotebookEditInput
from clawd_code_sdk.models.output_types import NotebookEditOutput
from clawd_code_sdk.models.tools._schema import schema_for
from clawd_code_sdk.models.tools.base import BaseClaudeCodeTool


class NotebookEditTool(BaseClaudeCodeTool[NotebookEditInput, NotebookEditOutput]):
    """Descriptor for the NotebookEdit tool. Edits cells in Jupyter notebooks."""

    kind: Literal["notebook_edit"] = Field("notebook_edit", init=False)

    tool_name: ClassVar = "NotebookEdit"
    description: ClassVar = "Edits cells in Jupyter notebook files."

    @property
    def input_schema(self) -> dict[str, Any]:
        return schema_for(NotebookEditInput)

    @property
    def output_schema(self) -> dict[str, Any]:
        return schema_for(NotebookEditOutput)

    def get_mcp_annotations(self) -> ToolAnnotations:
        return ToolAnnotations(
            title="Notebook Edit",
            readOnlyHint=False,
            destructiveHint=True,
            idempotentHint=False,
            openWorldHint=False,
        )
