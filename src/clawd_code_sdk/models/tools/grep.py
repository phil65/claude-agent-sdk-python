"""Grep tool descriptor."""

from __future__ import annotations

from typing import Any, ClassVar, Literal

from mcp.types import ToolAnnotations
from pydantic import Field

from clawd_code_sdk.models.input_types import GrepInput
from clawd_code_sdk.models.output_types import GrepOutput
from clawd_code_sdk.models.tools._schema import schema_for
from clawd_code_sdk.models.tools.base import BaseClaudeCodeTool


class GrepTool(BaseClaudeCodeTool[GrepInput, GrepOutput]):
    """Descriptor for the Grep tool. Powerful regex search built on ripgrep."""

    kind: Literal["grep"] = Field("grep", init=False)

    tool_name: ClassVar = "Grep"
    description: ClassVar = "Powerful search built on ripgrep with regex support."

    @property
    def input_schema(self) -> dict[str, Any]:
        return schema_for(GrepInput)

    @property
    def output_schema(self) -> dict[str, Any]:
        return schema_for(GrepOutput)

    def get_mcp_annotations(self) -> ToolAnnotations:
        return ToolAnnotations(
            title="Grep",
            readOnlyHint=True,
            destructiveHint=False,
            idempotentHint=True,
            openWorldHint=False,
        )
