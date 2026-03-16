"""AskUserQuestion tool descriptor."""

from __future__ import annotations

from typing import ClassVar, Literal

from mcp.types import ToolAnnotations
from pydantic import Field

from clawd_code_sdk.models.base import ToolName
from clawd_code_sdk.models.input_types import AskUserQuestionInput
from clawd_code_sdk.models.options import AskUserQuestionToolConfig
from clawd_code_sdk.models.output_types import AskUserQuestionOutput
from clawd_code_sdk.models.tools.base import BaseClaudeCodeTool


class AskUserQuestionTool(BaseClaudeCodeTool):
    """Descriptor for the AskUserQuestion tool. Asks the user clarifying questions."""

    kind: Literal["ask_user_question"] = Field("ask_user_question", init=False)

    tool_name: ClassVar[ToolName] = "AskUserQuestion"
    description: ClassVar[str] = "Asks the user clarifying questions with structured options."
    input_type: ClassVar[type[AskUserQuestionInput]] = AskUserQuestionInput
    output_type: ClassVar[type[AskUserQuestionOutput]] = AskUserQuestionOutput
    config_type: ClassVar[type[AskUserQuestionToolConfig]] = AskUserQuestionToolConfig

    def get_mcp_annotations(self) -> ToolAnnotations:
        return ToolAnnotations(
            title="Ask User Question",
            readOnlyHint=True,
            destructiveHint=False,
            idempotentHint=True,
            openWorldHint=False,
        )
