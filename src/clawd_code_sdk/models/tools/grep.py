"""Grep tool descriptor."""

from __future__ import annotations

from typing import ClassVar, Literal

from mcp.types import ToolAnnotations
from pydantic import Field

from clawd_code_sdk.models.base import ToolName
from clawd_code_sdk.models.input_types import GrepInput
from clawd_code_sdk.models.output_types import GrepOutput
from clawd_code_sdk.models.tools.base import BaseClaudeCodeTool


class GrepTool(BaseClaudeCodeTool):
    """Descriptor for the Grep tool. Powerful regex search built on ripgrep."""

    kind: Literal["grep"] = Field("grep", init=False)

    tool_name: ClassVar[ToolName] = "Grep"
    description: ClassVar[str] = "Powerful search built on ripgrep with regex support."
    input_type: ClassVar[type[GrepInput]] = GrepInput
    output_type: ClassVar[type[GrepOutput]] = GrepOutput

    def get_mcp_annotations(self) -> ToolAnnotations:
        return ToolAnnotations(
            title="Grep",
            readOnlyHint=True,
            destructiveHint=False,
            idempotentHint=True,
            openWorldHint=False,
        )
