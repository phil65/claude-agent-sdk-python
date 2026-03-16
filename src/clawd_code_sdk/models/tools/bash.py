"""Bash tool descriptor."""

from __future__ import annotations

from typing import ClassVar, Literal

from mcp.types import ToolAnnotations
from pydantic import Field

from clawd_code_sdk.models.base import ToolName
from clawd_code_sdk.models.input_types import BashInput
from clawd_code_sdk.models.output_types import BashOutput
from clawd_code_sdk.models.tools.base import BaseClaudeCodeTool


class BashTool(BaseClaudeCodeTool):
    """Descriptor for the Bash tool. Executes commands in a persistent shell."""

    kind: Literal["bash"] = Field("bash", init=False)

    tool_name: ClassVar[ToolName] = "Bash"
    description: ClassVar[str] = "Executes bash commands in a persistent shell session."
    input_type: ClassVar[type[BashInput]] = BashInput
    output_type: ClassVar[type[BashOutput]] = BashOutput

    def get_mcp_annotations(self) -> ToolAnnotations:
        return ToolAnnotations(
            title="Bash",
            readOnlyHint=False,
            destructiveHint=True,
            idempotentHint=False,
            openWorldHint=False,
        )
