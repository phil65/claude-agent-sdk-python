"""Skill tool descriptor."""

from __future__ import annotations

from typing import ClassVar, Literal

from mcp.types import ToolAnnotations
from pydantic import Field

from clawd_code_sdk.models.base import ToolName
from clawd_code_sdk.models.input_types import SkillInput
from clawd_code_sdk.models.output_types import SkillOutput
from clawd_code_sdk.models.tools.base import BaseClaudeCodeTool


class SkillTool(BaseClaudeCodeTool):
    """Descriptor for the Skill tool. Invokes a named skill (slash command)."""

    kind: Literal["skill"] = Field("skill", init=False)

    tool_name: ClassVar[ToolName] = "Skill"
    description: ClassVar[str] = "Invokes a named skill (slash command)."
    input_type: ClassVar[type[SkillInput]] = SkillInput
    output_type: ClassVar[type[SkillOutput]] = SkillOutput

    def get_mcp_annotations(self) -> ToolAnnotations:
        return ToolAnnotations(
            title="Skill",
        )
