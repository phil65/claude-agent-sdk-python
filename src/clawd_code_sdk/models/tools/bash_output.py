"""BashOutput tool descriptor."""

from __future__ import annotations

from typing import Any, ClassVar, Literal

from mcp.types import ToolAnnotations
from pydantic import Field

from clawd_code_sdk.models.input_types import BashOutputInput
from clawd_code_sdk.models.output_types import BashOutputOutput
from clawd_code_sdk.models.tools._schema import schema_for
from clawd_code_sdk.models.tools.base import BaseClaudeCodeTool


class BashOutputTool(BaseClaudeCodeTool[BashOutputInput, BashOutputOutput]):
    """Descriptor for the BashOutput tool. Retrieves output from a background shell."""

    kind: Literal["bash_output"] = Field("bash_output", init=False)

    tool_name: ClassVar = "BashOutput"
    description: ClassVar = "Retrieves output from a background bash shell."

    @property
    def input_schema(self) -> dict[str, Any]:
        return schema_for(BashOutputInput)

    @property
    def output_schema(self) -> dict[str, Any]:
        return schema_for(BashOutputOutput)

    def get_mcp_annotations(self) -> ToolAnnotations:
        return ToolAnnotations(
            title="Bash Output",
            readOnlyHint=True,
            destructiveHint=False,
            idempotentHint=True,
            openWorldHint=False,
        )
