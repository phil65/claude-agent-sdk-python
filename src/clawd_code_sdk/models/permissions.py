"""Permission system types."""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Literal, Self

from clawd_code_sdk.models.base import (
    ClaudeCodeBaseModel,
    PermissionBehavior,
    PermissionDecisionClassification,
    PermissionMode,
)
from clawd_code_sdk.models.input_types import AskUserQuestionInput, ToolInput


if TYPE_CHECKING:
    from clawd_code_sdk.models import SDKControlPermissionRequest


# Permission Update types (matching TypeScript SDK)
PermissionUpdateDestination = Literal[
    "userSettings",
    "projectSettings",
    "localSettings",
    "session",
    "cliArg",
]


class PermissionRuleValue(ClaudeCodeBaseModel):
    """Permission rule value."""

    tool_name: str
    rule_content: str | None = None


class BasePermissionUpdate(ClaudeCodeBaseModel):
    """Permission update configuration."""

    destination: PermissionUpdateDestination


class RulePermissionUpdate(BasePermissionUpdate):
    """Permission update configuration.

    ``behavior`` is required: Claude Code rejects a rule update without it and
    then ignores every update in the same response (upstream #1502). A rule
    with ``rule_content=None`` applies to the whole tool and is sent without a
    ``ruleContent`` key.
    """

    type: Literal["addRules", "replaceRules", "removeRules"]
    rules: list[PermissionRuleValue]
    behavior: PermissionBehavior


class DirectoryPermissionUpdate(BasePermissionUpdate):
    """Permission update configuration."""

    type: Literal["addDirectories", "removeDirectories"]
    directories: list[str]


class ModePermissionUpdate(BasePermissionUpdate):
    """Permission update configuration."""

    type: Literal["setMode"]
    mode: PermissionMode


PermissionUpdate = RulePermissionUpdate | DirectoryPermissionUpdate | ModePermissionUpdate


# Tool callback types
@dataclass
class ToolPermissionContext:
    """Context information for tool permission callbacks."""

    tool_use_id: str
    """Unique identifier for this specific tool call within the assistant message.

    Multiple tool calls in the same assistant message will have different tool_use_ids.
    """

    # signal: Any | None = None
    # """Reserved for future abort signal support. Currently always None."""

    agent_id: str | None = None
    """The agent that initiated the tool call, if in a multi-agent setup."""

    decision_reason: str | None = None
    """Why the CLI triggered the permission check."""

    suggestions: list[PermissionUpdate] = field(default_factory=list)
    """Permission suggestions from CLI for updating permissions.

    So the user won't be prompted again for this tool during this session.
    """

    blocked_path: str | None = None
    """The file path that triggered the permission request, if applicable.

    For example, when a Bash command tries to access a path outside allowed directories.
    """

    title: str | None = None
    """Full permission prompt sentence rendered by the bridge.

    E.g. "Claude wants to read foo.txt". Use this as the primary prompt
    text when present instead of reconstructing from toolName+input.
    """

    display_name: str | None = None
    """Short noun phrase for the tool action (e.g. "Read file").

    Suitable for button labels or compact UI.
    """

    description: str | None = None
    """Human-readable subtitle from the bridge.

    E.g. "Claude will have read and write access to files in ~/Downloads".
    """

    tool_name: str | None = None
    """The name of the tool that generated this permission request."""

    input: dict[str, Any] | None = None
    """The input to the tool that generated this permission request."""

    auto_mode_unchecked: bool = False
    """Auto mode's safety check did not run for this call: show it to a person.

    An allow covers this call only; permission updates sent with it are dropped.
    """

    non_blocking: bool = False
    """Claude does not wait for the answer (e.g. a call auto mode blocked in a turn that has
    ended): a host can leave its message box in place."""

    @classmethod
    def from_permission_request(cls, req: SDKControlPermissionRequest) -> Self:
        """Create a PermissionContext from a permission request."""
        return cls(
            tool_use_id=req.tool_use_id,
            agent_id=req.agent_id,
            decision_reason=req.decision_reason,
            suggestions=req.permission_suggestions or [],
            blocked_path=req.blocked_path,
            title=req.title,
            display_name=req.display_name,
            description=req.description,
            tool_name=req.tool_name,
            input=req.input,
            auto_mode_unchecked=bool(req.auto_mode_unchecked),
            non_blocking=bool(req.non_blocking),
        )


# Match TypeScript's PermissionResult structure
class PermissionResultAllow(ClaudeCodeBaseModel):
    """Allow permission result."""

    behavior: Literal["allow"] = "allow"
    updated_input: dict[str, Any] | None = None
    updated_permissions: list[PermissionUpdate] | None = None
    decision_classification: PermissionDecisionClassification | None = None


class PermissionResultDeny(ClaudeCodeBaseModel):
    """Deny permission result."""

    behavior: Literal["deny"] = "deny"
    message: str = ""
    interrupt: bool = False
    decision_classification: PermissionDecisionClassification | None = None


PermissionResult = PermissionResultAllow | PermissionResultDeny

CanUseTool = Callable[
    [str, ToolInput | dict[str, Any], ToolPermissionContext], Awaitable[PermissionResult]
]

OnUserQuestion = Callable[
    [AskUserQuestionInput, ToolPermissionContext], Awaitable[PermissionResult]
]
"""Callback for handling AskUserQuestion elicitation requests.

Called when Claude asks the user a clarifying question.
The callback should return a PermissionResultAllow with updated_input
containing the answers, or a PermissionResultDeny to cancel.
"""
