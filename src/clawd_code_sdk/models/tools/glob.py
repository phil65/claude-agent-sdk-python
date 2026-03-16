"""Glob tool descriptor."""

from __future__ import annotations

from typing import ClassVar, Literal

from mcp.types import ToolAnnotations
from pydantic import Field

from clawd_code_sdk.models.base import ToolName
from clawd_code_sdk.models.input_types import GlobInput
from clawd_code_sdk.models.output_types import GlobOutput
from clawd_code_sdk.models.tools.base import BaseClaudeCodeTool


class GlobTool(BaseClaudeCodeTool):
    """Descriptor for the Glob tool. Fast file pattern matching."""

    kind: Literal["glob"] = Field("glob", init=False)

    tool_name: ClassVar[ToolName] = "Glob"
    description: ClassVar[str] = "Fast file pattern matching."
    input_type: ClassVar[type[GlobInput]] = GlobInput
    output_type: ClassVar[type[GlobOutput]] = GlobOutput

    def get_mcp_annotations(self) -> ToolAnnotations:
        return ToolAnnotations(
            title="Glob",
            readOnlyHint=True,
            destructiveHint=False,
            idempotentHint=True,
            openWorldHint=False,
        )
