"""BashOutput tool descriptor."""

from __future__ import annotations

from typing import ClassVar, Literal

from mcp.types import ToolAnnotations
from pydantic import Field

from clawd_code_sdk.models.base import ToolName
from clawd_code_sdk.models.input_types import BashOutputInput
from clawd_code_sdk.models.output_types import BashOutputOutput
from clawd_code_sdk.models.tools.base import BaseClaudeCodeTool


class BashOutputTool(BaseClaudeCodeTool):
    """Descriptor for the BashOutput tool. Retrieves output from a background shell."""

    kind: Literal["bash_output"] = Field("bash_output", init=False)

    tool_name: ClassVar[ToolName] = "BashOutput"
    description: ClassVar[str] = "Retrieves output from a background bash shell."
    input_type: ClassVar[type[BashOutputInput]] = BashOutputInput
    output_type: ClassVar[type[BashOutputOutput]] = BashOutputOutput

    def get_mcp_annotations(self) -> ToolAnnotations:
        return ToolAnnotations(
            title="Bash Output",
            readOnlyHint=True,
            destructiveHint=False,
            idempotentHint=True,
            openWorldHint=False,
        )
