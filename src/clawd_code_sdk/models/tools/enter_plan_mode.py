"""EnterPlanMode tool descriptor."""

from __future__ import annotations

from typing import Any, ClassVar, Literal

from mcp.types import ToolAnnotations
from pydantic import Field

from clawd_code_sdk.models.input_types import EnterPlanModeInput
from clawd_code_sdk.models.output_types import EnterPlanModeOutput
from clawd_code_sdk.models.tools._schema import schema_for
from clawd_code_sdk.models.tools.base import BaseClaudeCodeTool


class EnterPlanModeTool(BaseClaudeCodeTool[EnterPlanModeInput, EnterPlanModeOutput]):
    """Descriptor for the EnterPlanMode tool. Enters planning mode."""

    kind: Literal["enter_plan_mode"] = Field("enter_plan_mode", init=False)

    tool_name: ClassVar = "EnterPlanMode"
    description: ClassVar = "Enters planning mode."

    @property
    def input_schema(self) -> dict[str, Any]:
        return schema_for(EnterPlanModeInput)

    @property
    def output_schema(self) -> dict[str, Any]:
        return schema_for(EnterPlanModeOutput)

    def get_mcp_annotations(self) -> ToolAnnotations:
        return ToolAnnotations(
            title="Enter Plan Mode",
            readOnlyHint=True,
            destructiveHint=False,
            idempotentHint=True,
            openWorldHint=False,
        )
