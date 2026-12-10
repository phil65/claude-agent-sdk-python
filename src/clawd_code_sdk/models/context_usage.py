"""Context window usage breakdown models."""

from typing import Literal

from pydantic import ConfigDict, Field

from clawd_code_sdk.models.base import ClaudeCodeBaseModel
from clawd_code_sdk.models.usage import ModelUsage, Usage


ContextUsageCategoryId = Literal[
    "system_prompt",
    "system_tools",
    "mcp_tools",
    "mcp_instructions",
    "mcp_tools_deferred",
    "system_tools_deferred",
    "custom_agents",
    "memory_files",
    "skills",
    "messages",
    "autocompact_buffer",
    "compact_buffer",
    "free_space",
]
ContextUsageKind = Literal["used", "free", "buffer", "deferred"]


class ContextUsageCategory(ClaudeCodeBaseModel):
    """A single category in the context usage breakdown."""

    id: ContextUsageCategoryId | None = None
    name: str
    tokens: int
    color: str
    is_deferred: bool | None = None
    kind: ContextUsageKind | None = None


class ContextUsageGridCell(ClaudeCodeBaseModel):
    """A single cell in the context usage grid visualization."""

    color: str
    is_filled: bool
    category_name: str
    tokens: int
    percentage: float
    square_fullness: float


class ContextUsageMemoryFile(ClaudeCodeBaseModel):
    """A memory file contributing to context usage."""

    path: str
    type: str
    tokens: int


class ContextUsageMcpTool(ClaudeCodeBaseModel):
    """An MCP tool contributing to context usage."""

    name: str
    server_name: str
    tokens: int
    is_loaded: bool | None = None


class ContextUsageMcpInstructions(ClaudeCodeBaseModel):
    """MCP server instructions contributing to context usage."""

    server_name: str
    tokens: int


class ContextUsageDeferredBuiltinTool(ClaudeCodeBaseModel):
    """A deferred builtin tool contributing to context usage."""

    name: str
    tokens: int
    is_loaded: bool


class ContextUsageSystemTool(ClaudeCodeBaseModel):
    """A system tool contributing to context usage."""

    name: str
    tokens: int


class ContextUsageSystemPromptSection(ClaudeCodeBaseModel):
    """A system prompt section contributing to context usage."""

    name: str
    tokens: int


class ContextUsageAgent(ClaudeCodeBaseModel):
    """An agent contributing to context usage."""

    agent_type: str
    source: str
    plugin_id: str | None = None
    path: str | None = None
    tokens: int


class ContextUsageSlashCommands(ClaudeCodeBaseModel):
    """Slash commands context usage summary."""

    total_commands: int
    included_commands: int
    tokens: int


class ContextUsageSkillFrontmatter(ClaudeCodeBaseModel):
    """A single skill's frontmatter contributing to context usage."""

    name: str
    source: str
    plugin_name: str | None = None
    plugin_id: str | None = None
    path: str | None = None
    tokens: int


class ContextUsageSkills(ClaudeCodeBaseModel):
    """Skills context usage summary."""

    total_skills: int
    included_skills: int
    tokens: int
    skill_frontmatter: list[ContextUsageSkillFrontmatter]


class ContextUsageToolCallBreakdown(ClaudeCodeBaseModel):
    """Token breakdown for a specific tool call type."""

    name: str
    call_tokens: int
    result_tokens: int


class ContextUsageAttachmentBreakdown(ClaudeCodeBaseModel):
    """Token breakdown for a specific attachment type."""

    name: str
    tokens: int


class ContextUsageMessageBreakdown(ClaudeCodeBaseModel):
    """Breakdown of message tokens by category."""

    tool_call_tokens: int
    tool_result_tokens: int
    attachment_tokens: int
    assistant_message_tokens: int
    user_message_tokens: int
    redirected_context_tokens: int
    unattributed_tokens: int
    tool_calls_by_type: list[ContextUsageToolCallBreakdown]
    attachments_by_type: list[ContextUsageAttachmentBreakdown]


class SDKControlGetContextUsageResponse(ClaudeCodeBaseModel):
    """Breakdown of current context window usage by category."""

    categories: list[ContextUsageCategory]
    total_tokens: int
    max_tokens: int
    raw_max_tokens: int
    percentage: float
    grid_rows: list[list[ContextUsageGridCell]]
    model: str
    memory_files: list[ContextUsageMemoryFile]
    mcp_tools: list[ContextUsageMcpTool]
    mcp_instructions: list[ContextUsageMcpInstructions] | None = None
    deferred_builtin_tools: list[ContextUsageDeferredBuiltinTool] | None = None
    system_tools: list[ContextUsageSystemTool] | None = None
    system_prompt_sections: list[ContextUsageSystemPromptSection] | None = None
    agents: list[ContextUsageAgent]
    slash_commands: ContextUsageSlashCommands | None = None
    skills: ContextUsageSkills | None = None
    auto_compact_threshold: int | None = None
    autocompact_source: str | None = Field(default=None, alias="autocompactSource")
    """Where the auto-compact threshold came from, e.g. "model-default" (undocumented)."""
    is_auto_compact_enabled: bool
    message_breakdown: ContextUsageMessageBreakdown | None = None
    api_usage: Usage | None = None


# --- Compact context usage snapshot attached to assistant messages (snake_case wire format) ---


class SDKContextUsageOverLimit(ClaudeCodeBaseModel):
    """How far the context is over its limit."""

    tokens_over: int
    kind: Literal["hard_limit", "compaction_window"]


class SDKContextUsageCategory(ClaudeCodeBaseModel):
    """A category in the compact context usage snapshot."""

    name: str
    tokens: int
    kind: ContextUsageKind


class SDKContextUsageMcpTool(ClaudeCodeBaseModel):
    """MCP tool entry in the compact context usage snapshot."""

    name: str
    server_name: str
    tokens: int


class SDKContextUsageMemoryFile(ClaudeCodeBaseModel):
    """Memory file entry in the compact context usage snapshot."""

    path: str
    type: str
    tokens: int


class SDKContextUsageAgent(ClaudeCodeBaseModel):
    """Agent entry in the compact context usage snapshot."""

    agent_type: str
    source: str
    tokens: int


class SDKContextUsageSkill(ClaudeCodeBaseModel):
    """Skill entry in the compact context usage snapshot."""

    name: str
    source: str
    plugin_name: str | None = None
    tokens: int


class SDKContextUsage(ClaudeCodeBaseModel):
    """Compact context usage snapshot, attached to assistant messages."""

    model: str
    total_tokens: int
    raw_max_tokens: int
    percentage: float
    over_limit: SDKContextUsageOverLimit | None = None
    categories: list[SDKContextUsageCategory]
    mcp_tools: list[SDKContextUsageMcpTool]
    memory_files: list[SDKContextUsageMemoryFile]
    agents: list[SDKContextUsageAgent]
    skills: list[SDKContextUsageSkill] | None = None


# --- Usage report (session cost + rate limits) attached to assistant messages ---


class UsageReportSession(ClaudeCodeBaseModel):
    """Session-level cost/usage totals."""

    total_cost_usd: float
    total_api_duration_ms: float
    total_duration_ms: float
    total_lines_added: int
    total_lines_removed: int
    model_usage: dict[str, ModelUsage]


class UsageReportDisplayName(ClaudeCodeBaseModel):
    """Wrapper holding a display name."""

    display_name: str
    id: str | None = None


class UsageReportLimitScope(ClaudeCodeBaseModel):
    """Scope of a rate limit."""

    model: UsageReportDisplayName | None = None
    surface: UsageReportDisplayName | None = None


class UsageReportLimit(ClaudeCodeBaseModel):
    """A single rate limit entry (a row of the claude.ai usage endpoint).

    Server-defined like the other usage models: unknown fields are ignored even in strict
    (test) mode.
    """

    model_config = ConfigDict(extra="ignore")

    kind: str
    group: str
    percent: float
    percent_precise: float | None = None
    """The same percentage to one decimal, for display (use ``percent`` for limits)."""
    resets_at: str | None
    scope: UsageReportLimitScope | None = None
    severity: str
    is_active: bool


class UsageReportExtraUsage(ClaudeCodeBaseModel):
    """Extra (overage) usage state.

    Passed through from the claude.ai usage endpoint, which adds fields freely; unknown
    fields are ignored even in strict (test) mode.
    """

    model_config = ConfigDict(extra="ignore")

    is_enabled: bool
    monthly_limit: float | None
    """Monthly spend limit in minor units of ``currency`` (see ``decimal_places``)."""
    used_credits: float | None
    """Spend so far this month, in minor units of ``currency``."""
    utilization: float | None
    currency: str | None = None
    decimal_places: int | None = None
    """Decimal places of ``currency``: amounts are ``value / 10**decimal_places`` (cents for
    USD when absent)."""
    disabled_reason: str | None = None
    """Why extra usage is off (server-defined), when it is."""
    user_disabled: bool | None = None
    """The user turned extra usage off."""
    spend_limit_reached: bool | None = None
    """The monthly spend limit is used up."""


class UsageReportRateLimits(ClaudeCodeBaseModel):
    """Rate limit state."""

    limits: list[UsageReportLimit] | None
    extra_usage: UsageReportExtraUsage | None = None


class UsageWindow(ClaudeCodeBaseModel):
    """Utilization of one plan rate-limit window."""

    model_config = ConfigDict(extra="ignore")  # server-defined, see UsageReportExtraUsage

    utilization: float | None
    """Percentage of the window used, 0-100."""
    utilization_precise: float | None = None
    """The same percentage to one decimal, for display (use ``utilization`` for limits)."""
    resets_at: str | None
    """ISO 8601 timestamp of the window's reset."""


class ModelScopedUsageWindow(UsageWindow):
    """Per-model weekly window."""

    display_name: str


class UsageMoney(ClaudeCodeBaseModel):
    """An amount in minor units (amount_minor / 10**exponent in currency)."""

    model_config = ConfigDict(extra="ignore")

    amount_minor: int
    currency: str
    exponent: int

    @property
    def amount(self) -> float:
        """The amount in major units (e.g. dollars)."""
        return self.amount_minor / 10**self.exponent


class UsageSpend(ClaudeCodeBaseModel):
    """Usage-credit spend beyond the plan windows (undocumented, server-defined)."""

    model_config = ConfigDict(extra="ignore")

    enabled: bool = False
    used: UsageMoney | None = None
    limit: UsageMoney | None = None
    percent: float | None = None
    """Share of the spend limit used, 0-100."""
    severity: str | None = None


class UsageRateLimits(ClaudeCodeBaseModel):
    """Plan rate-limit windows from the claude.ai usage endpoint.

    Only the fields documented by the TypeScript SDK are modelled; the endpoint carries
    many experimental extras, which are ignored.
    """

    model_config = ConfigDict(extra="ignore")

    five_hour: UsageWindow | None = None
    seven_day: UsageWindow | None = None
    seven_day_oauth_apps: UsageWindow | None = None
    seven_day_opus: UsageWindow | None = None
    seven_day_sonnet: UsageWindow | None = None
    model_scoped: list[ModelScopedUsageWindow] | None = None
    """Per-model weekly windows (absent when unknown, empty when there are none)."""
    extra_usage: UsageReportExtraUsage | None = None
    limits: list[UsageReportLimit] | None = None
    """The server's usage rows, in the server's order (render verbatim)."""
    spend: UsageSpend | None = None
    """Usage-credit spend (not documented by the TypeScript SDK; may change)."""


class SDKUsageReport(ClaudeCodeBaseModel):
    """Session usage report (same data as /usage)."""

    session: UsageReportSession
    rate_limits: UsageReportRateLimits | None
