"""AskUserQuestion tool descriptor."""

from __future__ import annotations

from typing import Any, ClassVar, Literal

from mcp.types import ToolAnnotations
from pydantic import Field

from clawd_code_sdk.models.input_types import AskUserQuestionInput
from clawd_code_sdk.models.options import AskUserQuestionToolConfig
from clawd_code_sdk.models.output_types import AskUserQuestionOutput
from clawd_code_sdk.models.tools._schema import schema_for
from clawd_code_sdk.models.tools.base import BaseClaudeCodeTool


class AskUserQuestionTool(BaseClaudeCodeTool[AskUserQuestionInput, AskUserQuestionOutput]):
    """Descriptor for the AskUserQuestion tool. Asks the user clarifying questions."""

    kind: Literal["ask_user_question"] = Field("ask_user_question", init=False)

    tool_name: ClassVar = "AskUserQuestion"
    description: ClassVar = "Asks the user clarifying questions with structured options."
    config_type: ClassVar = AskUserQuestionToolConfig

    @property
    def input_schema(self) -> dict[str, Any]:
        return schema_for(AskUserQuestionInput)

    @property
    def output_schema(self) -> dict[str, Any]:
        return schema_for(AskUserQuestionOutput)

    def get_mcp_annotations(self) -> ToolAnnotations:
        return ToolAnnotations(
            title="Ask User Question",
            readOnlyHint=True,
            destructiveHint=False,
            idempotentHint=True,
            openWorldHint=False,
        )
