"""Bash tool descriptor."""

from __future__ import annotations

from typing import Any, ClassVar, Literal

from mcp.types import ToolAnnotations
from pydantic import Field

from clawd_code_sdk.models.input_types import BashInput
from clawd_code_sdk.models.output_types import BashOutput
from clawd_code_sdk.models.tools._schema import schema_for
from clawd_code_sdk.models.tools.base import BaseClaudeCodeTool


class BashTool(BaseClaudeCodeTool[BashInput, BashOutput]):
    """Descriptor for the Bash tool. Executes commands in a persistent shell."""

    kind: Literal["bash"] = Field("bash", init=False)

    tool_name: ClassVar = "Bash"
    description: ClassVar = "Executes bash commands in a persistent shell session."

    @property
    def input_schema(self) -> dict[str, Any]:
        return schema_for(BashInput)

    @property
    def output_schema(self) -> dict[str, Any]:
        return schema_for(BashOutput)

    def get_mcp_annotations(self) -> ToolAnnotations:
        return ToolAnnotations(
            title="Bash",
            readOnlyHint=False,
            destructiveHint=True,
            idempotentHint=False,
            openWorldHint=False,
        )
