"""KillBash tool descriptor."""

from __future__ import annotations

from typing import ClassVar, Literal

from mcp.types import ToolAnnotations
from pydantic import Field

from clawd_code_sdk.models.input_types import KillShellInput
from clawd_code_sdk.models.output_types import KillShellOutput
from clawd_code_sdk.models.tools.base import BaseClaudeCodeTool


class KillBashTool(BaseClaudeCodeTool):
    """Descriptor for the KillBash tool. Kills a running background shell."""

    kind: Literal["kill_bash"] = Field("kill_bash", init=False)

    tool_name: ClassVar = "KillBash"
    description: ClassVar = "Kills a running background bash shell."
    input_type: ClassVar = KillShellInput
    output_type: ClassVar = KillShellOutput

    def get_mcp_annotations(self) -> ToolAnnotations:
        return ToolAnnotations(
            title="Kill Bash",
            readOnlyHint=False,
            destructiveHint=True,
            idempotentHint=True,
            openWorldHint=False,
        )
