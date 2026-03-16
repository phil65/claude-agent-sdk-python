"""Skill tool descriptor."""

from __future__ import annotations

from typing import ClassVar, Literal

from mcp.types import ToolAnnotations
from pydantic import Field

from clawd_code_sdk.models.input_types import SkillInput
from clawd_code_sdk.models.output_types import SkillOutput
from clawd_code_sdk.models.tools.base import BaseClaudeCodeTool


class SkillTool(BaseClaudeCodeTool):
    """Descriptor for the Skill tool. Invokes a named skill (slash command)."""

    kind: Literal["skill"] = Field("skill", init=False)

    tool_name: ClassVar = "Skill"
    description: ClassVar = "Invokes a named skill (slash command)."
    input_type: ClassVar = SkillInput
    output_type: ClassVar = SkillOutput

    def get_mcp_annotations(self) -> ToolAnnotations:
        return ToolAnnotations(
            title="Skill",
        )
