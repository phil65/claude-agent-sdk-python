"""ExitPlanMode tool descriptor."""

from __future__ import annotations

from typing import ClassVar, Literal

from mcp.types import ToolAnnotations
from pydantic import Field

from clawd_code_sdk.models.input_types import ExitPlanModeInput
from clawd_code_sdk.models.output_types import ExitPlanModeOutput
from clawd_code_sdk.models.tools.base import BaseClaudeCodeTool


class ExitPlanModeTool(BaseClaudeCodeTool):
    """Descriptor for the ExitPlanMode tool. Exits planning mode for user approval."""

    kind: Literal["exit_plan_mode"] = Field("exit_plan_mode", init=False)

    tool_name: ClassVar = "ExitPlanMode"
    description: ClassVar = "Exits planning mode and presents the plan for user approval."
    input_type: ClassVar = ExitPlanModeInput
    output_type: ClassVar = ExitPlanModeOutput

    def get_mcp_annotations(self) -> ToolAnnotations:
        return ToolAnnotations(
            title="Exit Plan Mode",
            readOnlyHint=True,
            destructiveHint=False,
            idempotentHint=True,
            openWorldHint=False,
        )
