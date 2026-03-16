"""EnterPlanMode tool descriptor."""

from __future__ import annotations

from typing import ClassVar, Literal

from mcp.types import ToolAnnotations
from pydantic import Field

from clawd_code_sdk.models.input_types import EnterPlanModeInput
from clawd_code_sdk.models.output_types import EnterPlanModeOutput
from clawd_code_sdk.models.tools.base import BaseClaudeCodeTool


class EnterPlanModeTool(BaseClaudeCodeTool):
    """Descriptor for the EnterPlanMode tool. Enters planning mode."""

    kind: Literal["enter_plan_mode"] = Field("enter_plan_mode", init=False)

    tool_name: ClassVar = "EnterPlanMode"
    description: ClassVar = "Enters planning mode."
    input_type: ClassVar = EnterPlanModeInput
    output_type: ClassVar = EnterPlanModeOutput

    def get_mcp_annotations(self) -> ToolAnnotations:
        return ToolAnnotations(
            title="Enter Plan Mode",
            readOnlyHint=True,
            destructiveHint=False,
            idempotentHint=True,
            openWorldHint=False,
        )
