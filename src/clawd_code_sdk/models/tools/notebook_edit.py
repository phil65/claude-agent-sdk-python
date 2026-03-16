"""NotebookEdit tool descriptor."""

from __future__ import annotations

from typing import ClassVar, Literal

from mcp.types import ToolAnnotations
from pydantic import Field

from clawd_code_sdk.models.base import ToolName
from clawd_code_sdk.models.input_types import NotebookEditInput
from clawd_code_sdk.models.output_types import NotebookEditOutput
from clawd_code_sdk.models.tools.base import BaseClaudeCodeTool


class NotebookEditTool(BaseClaudeCodeTool):
    """Descriptor for the NotebookEdit tool. Edits cells in Jupyter notebooks."""

    kind: Literal["notebook_edit"] = Field("notebook_edit", init=False)

    tool_name: ClassVar[ToolName] = "NotebookEdit"
    description: ClassVar[str] = "Edits cells in Jupyter notebook files."
    input_type: ClassVar[type[NotebookEditInput]] = NotebookEditInput
    output_type: ClassVar[type[NotebookEditOutput]] = NotebookEditOutput

    def get_mcp_annotations(self) -> ToolAnnotations:
        return ToolAnnotations(
            title="Notebook Edit",
            readOnlyHint=False,
            destructiveHint=True,
            idempotentHint=False,
            openWorldHint=False,
        )
