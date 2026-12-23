"""Claude SDK Client for interacting with Claude Code."""

import asyncio
import contextlib
import logging
import os
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal, Self, cast, get_args
from uuid import uuid4

import anyenv
import anyio
from pydantic import ValidationError

from clawd_code_sdk._errors import CLIConnectionError, MessageParseError
from clawd_code_sdk._internal.option_warnings import warn_if_can_use_tool_shadowed
from clawd_code_sdk._internal.query import Query
from clawd_code_sdk._internal.transport.subprocess_utils import check_claude_version
from clawd_code_sdk.models import (
    AssistantMessage,
    ClaudeAgentOptions,
    ClaudeCodeModelInfo,
    ClaudeCodeServerInfo,
    ClaudeOAuthWaitForCompletionResponse,
    GetSettingsResponse,
    InitSystemMessage,
    McpAuthenticateResponse,
    McpSetServersResult,
    McpStatusResponse,
    MessageUnion,
    NewSession,
    RemoteControlResponse,
    ResultErrorMessage,
    ResultSuccessMessage,
    SDKControlApplyFlagSettingsRequest,
    SDKControlBackgroundTasksRequest,
    SDKControlCancelAsyncMessageRequest,
    SDKControlChannelEnableRequest,
    SDKControlClaudeOAuthWaitForCompletionRequest,
    SDKControlEndSessionRequest,
    SDKControlGenerateSessionTitleRequest,
    SDKControlGetBinaryVersionRequest,
    SDKControlGetContextUsageRequest,
    SDKControlGetContextUsageResponse,
    SDKControlGetHooksListingRequest,
    SDKControlGetSettingsRequest,
    SDKControlGetTaskOutputRequest,
    SDKControlGetTaskOutputResponse,
    SDKControlGetUsageRequest,
    SDKControlGetUsageResponse,
    SDKControlInitializeRequest,
    SDKControlInterruptRequest,
    SDKControlInterruptResponse,
    SDKControlListModelsRequest,
    SDKControlListPermissionRulesRequest,
    SDKControlMcpAuthenticateRequest,
    SDKControlMcpCallRequest,
    SDKControlMcpClearAuthRequest,
    SDKControlMcpOAuthCallbackUrlRequest,
    SDKControlMcpReadResourceRequest,
    SDKControlMcpReadResourceResponse,
    SDKControlMcpReconnectRequest,
    SDKControlMcpSetServersRequest,
    SDKControlMcpStatusRequest,
    SDKControlMcpToggleRequest,
    SDKControlReadFileRequest,
    SDKControlReadFileResponse,
    SDKControlRegisterRepoRootRequest,
    SDKControlReloadOutputStylesRequest,
    SDKControlReloadOutputStylesResponse,
    SDKControlReloadSkillsRequest,
    SDKControlReloadSkillsResponse,
    SDKControlRemoteControlRequest,
    SDKControlRewindFilesRequest,
    SDKControlSeedReadStateRequest,
    SDKControlSetMaxThinkingTokensRequest,
    SDKControlSetModelRequest,
    SDKControlSetPermissionModeRequest,
    SDKControlSetPermissionModeResponse,
    SDKControlSideQuestionRequest,
    SDKControlStopTaskRequest,
    SDKControlUpdateSettingsRequest,
    SessionStateChangedMessage,
    SideQuestionResponse,
    StatusSystemMessage,
    Usage,
    UserMessage,
    UserTextPrompt,
    message_adapter,
)
from clawd_code_sdk.models.system_messages import SystemMessageUnion


if TYPE_CHECKING:
    from collections.abc import AsyncIterator

    from clawd_code_sdk import Transport
    from clawd_code_sdk.models import (
        ClaudeCodeAgentInfo,
        ClaudeCodeCommandInfo,
        ClaudeCodeSettings,
        ExternalMcpServerConfig,
        McpServerStatusEntry,
        Message,
        PermissionMode,
        SessionState,
        UserPrompt,
    )
    from clawd_code_sdk.models.messages import MessagePriority
    from clawd_code_sdk.models.system_messages import SDKStatus


_RECORD_PATH = os.environ.get("CLAWD_RECORD_MESSAGES")
_record_file = Path(_RECORD_PATH).open("a") if _RECORD_PATH else None  # noqa: SIM115


logger = logging.getLogger(__name__)

STRICT_MESSAGES_ENV = "CLAWD_STRICT_MESSAGES"
"""Env var: when truthy, an unknown CLI message type ends ``receive_messages`` with an error."""

_KNOWN_MESSAGE_TYPES = frozenset(m.model_fields["type"].default for m in get_args(MessageUnion))
_KNOWN_SYSTEM_SUBTYPES = frozenset(
    m.model_fields["subtype"].default for m in get_args(SystemMessageUnion)
)
_warned_unknown_kinds: set[str] = set()


def strict_messages() -> bool:
    """Whether unknown message types raise instead of being skipped (``CLAWD_STRICT_MESSAGES``)."""
    value = os.environ.get(STRICT_MESSAGES_ENV, "").strip().lower()
    return value in {"1", "true", "yes", "on"}


def unknown_message_kind(data: Any) -> str | None:
    """Return the type (``"system/<subtype>"`` for system messages) if no model covers it.

    Returns None for modelled types, also when the message itself is malformed.
    """
    if not isinstance(data, dict) or not isinstance(msg_type := data.get("type"), str):
        return None
    if msg_type not in _KNOWN_MESSAGE_TYPES:
        return msg_type
    if msg_type == "system" and (subtype := data.get("subtype")) not in _KNOWN_SYSTEM_SUBTYPES:
        return f"system/{subtype}"
    return None


def parse_message(data: dict[str, Any]) -> Message:
    """Parse message from CLI output into typed Message objects.

    Args:
        data: Raw message dictionary from CLI output

    Returns:
        Parsed Message object

    Raises:
        MessageParseError: If parsing fails or message type is unrecognized
    """
    if _record_file is not None:
        _record_file.write(anyenv.dump_json(data) + "\n")
        _record_file.flush()
    try:
        return message_adapter.validate_python(data)
    except ValidationError as e:
        msg_type = data.get("type", "<missing>") if isinstance(data, dict) else type(data).__name__
        raise MessageParseError(f"Failed to parse message (type={msg_type}): {e}", data) from e


class ClaudeSDKClient:
    """Client for bidirectional, interactive conversations with Claude Code.

    Key features:
    - **Bidirectional**: Send and receive messages at any time
    - **Stateful**: Maintains conversation context across messages
    - **Interactive**: Send follow-ups based on responses
    - **Control flow**: Support for interrupts and session management

    Caveat: As of v0.0.21, you cannot use a ClaudeSDKClient instance across
    different async runtime contexts (e.g., different trio nurseries or asyncio
    task groups). The client internally maintains a persistent anyio task group
    for reading messages that remains active from connect() until disconnect().
    This means you must complete all operations with the client within the same
    async context where it was connected. Ideally, this limitation should not
    exist.
    """

    def __init__(
        self,
        options: ClaudeAgentOptions | None = None,
        transport: Transport | None = None,
    ) -> None:
        """Initialize Claude SDK client."""
        options = options or ClaudeAgentOptions()
        self.options = options
        self._custom_transport = transport
        self._query: Query | None = None
        self._initialization_result: ClaudeCodeServerInfo | None = None
        self.session_usage: Usage = Usage()
        """Cumulative token usage across all queries in this session."""
        self.session_state: SessionState = "idle"
        """The CLI's session state: from the initialize answer, then ``session_state_changed``."""
        self.query_usage: Usage = Usage()
        """Token usage for the current/last query only (reset on each query() call)."""
        self.session_cost: float = 0.0
        """Cumulative cost in USD across all queries in this session."""
        self.query_cost: float = 0.0
        """Cost in USD for the current/last query only (reset on each query() call)."""
        self.status: SDKStatus | None = None
        """Current client status, or None when idle."""

        self._logfire_prompt: str | None = None
        self._cli_version_checked = False

    def _ensure_connected(self) -> Query:
        """Return the active Query, raising if not connected."""
        if not self._query:
            raise CLIConnectionError("Not connected. Call connect() first.")
        return self._query

    async def connect(self) -> None:
        """Connect to Claude Code CLI and initialize the session."""
        # Use provided custom transport or create subprocess transport
        warn_if_can_use_tool_shadowed(self.options)
        self._query = Query.from_options(self.options, self._custom_transport)
        try:
            await self._query.transport.connect()
            await self._query.start()
            await self._initialize()
        except BaseException:
            # `async with` never reaches __aexit__ when connect() fails: don't leak the
            # CLI process and the reader task.
            # Shielded: an anyio scope that cancelled connect() stays cancelled.
            with anyio.CancelScope(shield=True), contextlib.suppress(Exception):
                await self.disconnect()  # the connect error is the one to see
            self._query = None
            raise

    async def _initialize(self) -> None:
        """Send the initialize control request to the CLI."""
        query = self._ensure_connected()
        options = self.options
        match options.system_prompt, options.include_builtin_system_prompt:
            case None, False:
                system_prompt: list[str] | None = [""]  # Clear the builtin prompt
                append_system_prompt: str | None = None
            case None, True:
                system_prompt = None  # Use the builtin prompt
                append_system_prompt = None
            case str() as prompt_str, True:
                system_prompt = None
                append_system_prompt = prompt_str
            case list() as prompt_list, True:
                system_prompt = None
                append_system_prompt = "\n".join(prompt_list)
            case str() as prompt_str, False:
                system_prompt = [prompt_str]
                append_system_prompt = None
            case list() as prompt_list, False:
                system_prompt = prompt_list
                append_system_prompt = None

        # Calculate initialize timeout
        initialize_timeout_ms = int(os.environ.get("CLAUDE_CODE_STREAM_CLOSE_TIMEOUT", "60000"))
        initialize_timeout = max(initialize_timeout_ms / 1000.0, 60.0)
        match options.get_session():
            case NewSession() as s:
                title = s.title
            case _:
                title = None
        hooks_config = query.build_hooks_config()
        capture = options.capture_sdk_mcp_manifests and not os.environ.get(
            "CLAUDE_AGENT_SDK_DISABLE_MCP_MANIFESTS"
        )
        manifests = await query.capture_sdk_mcp_manifests() if capture else None
        request = SDKControlInitializeRequest(
            hooks=hooks_config,
            agents={name: d.to_wire_model() for name, d in (options.agents or {}).items()} or None,
            system_prompt=system_prompt,
            append_system_prompt=append_system_prompt,
            json_schema=options.get_json_schema(),
            prompt_suggestions=options.prompt_suggestions,
            ask_when_auto_mode_cannot_check=options.ask_when_auto_mode_cannot_check,
            exclude_dynamic_sections=options.exclude_dynamic_sections,
            sdk_mcp_servers=list(query.sdk_mcp_servers.keys()) or None,
            sdk_mcp_server_configs=options.sdk_mcp_server_configs(),
            sdk_mcp_server_manifests=manifests,
            plugins=(plugins := options.initialize_plugins()),
            mcp_servers=(mcp_servers := options.initialize_mcp_servers()),
            settings=(settings := options.initialize_settings()),
            agent_progress_summaries=options.agent_progress_summaries,
            title=title,
            skills=options.skills,
            plan_mode_instructions=options.plan_mode_instructions,
            system_prompt_snapshot=options.system_prompt_snapshot,
            forward_subagent_text=options.forward_subagent_text or None,
            tool_aliases=options.tool_aliases,
            per_task_stop_affordance=options.per_task_stop_affordance,
        )
        response = await query._send_control_request(request, timeout=initialize_timeout)
        self._initialization_result = info = ClaudeCodeServerInfo.model_validate(response)
        # A resume can start a run before any prompt: a tool call that a hook deferred
        # (CLI 2.1.337+ answers initialize after starting it)
        match info.session_state:
            case "idle" | "running" | "requires_action" as state:
                self.session_state = state
        if info.resumes_deferred_tool and self.session_state == "idle":
            self.session_state = "running"
        # CLIs that predate the field: checked on the first system/init message instead
        if info.claude_code_version is not None:
            check_claude_version(info.claude_code_version)
            self._cli_version_checked = True
        if mcp_servers is not None and info.mcp_servers_applied is not True:
            # Absent on CLIs that predate the field: they never read `mcpServers`
            raise CLIConnectionError(
                "Claude Code did not take the MCP servers sent in the initialize request. "
                'Update Claude Code (2.1.261 or newer) or set mcp_servers_delivery="argv".'
            )
        if settings is not None and info.settings_applied is not True:
            # Absent on CLIs that predate the field: they never read `settings`
            raise CLIConnectionError(
                "Claude Code did not take the settings sent in the initialize request. "
                'Update Claude Code (2.1.327 or newer) or set settings_delivery="argv".'
            )
        if plugins is not None and info.plugins_applied is not True:
            raise CLIConnectionError(
                "Claude Code did not load the plugins sent in the initialize request. "
                'Update Claude Code or set plugin_delivery="argv".'
            )
        blocks_on_failure = any(
            m.on_failure not in (None, "continue")
            for matchers in (options.hooks or {}).values()
            for m in matchers
        )
        if blocks_on_failure:
            if not info.hook_on_failure_supported:
                raise CLIConnectionError(
                    "The process answering initialize does not honor on_failure on hook "
                    "matchers, so a failing hook would not block. "
                    'Update Claude Code or remove on_failure="block".'
                )
            if info.hooks_applied is False:
                raise CLIConnectionError(
                    "This session was already running and did not register your hooks, "
                    'so a hook set to on_failure="block" would never run.'
                )

    async def receive_messages(self) -> AsyncIterator[Message]:
        """Receive all messages from Claude."""
        query = self._ensure_connected()
        async for data in query.receive_messages():
            try:
                message = parse_message(data)
            except MessageParseError:
                # A newer CLI may send message types this SDK does not model yet: skip
                # them unless CLAWD_STRICT_MESSAGES is set. Malformed known types raise.
                if (kind := unknown_message_kind(data)) is None or strict_messages():
                    raise
                if kind not in _warned_unknown_kinds:
                    _warned_unknown_kinds.add(kind)
                    logger.warning(
                        "Skipping unknown Claude Code message type %r (set %s=1 to raise)",
                        kind,
                        STRICT_MESSAGES_ENV,
                    )
                continue
            match message:
                case AssistantMessage():
                    message.raise_if_api_error()
                case StatusSystemMessage(status=status):
                    self.status = status
                case InitSystemMessage(claude_code_version=version) if (
                    not self._cli_version_checked
                ):
                    check_claude_version(version)
                    self._cli_version_checked = True
                case SessionStateChangedMessage(state=state):
                    self.session_state = state
                case (
                    ResultSuccessMessage(usage=usage, total_cost_usd=total_cost)
                    | ResultErrorMessage(usage=usage, total_cost_usd=total_cost)
                ):
                    self.query_usage.accumulate(usage)
                    self.session_usage.accumulate(usage)
                    # total_cost_usd is cumulative; a query adds the delta of each of its
                    # results (a steered query has one per cycle)
                    self.query_cost += total_cost - self.session_cost
                    self.session_cost = total_cost
            yield message

    async def query(
        self,
        *prompts: str | UserPrompt,
        session_id: str = "default",
        parent_tool_use_id: str | None = None,
        should_query: bool = True,
        priority: MessagePriority | None = None,
        uuid: str | None = None,
    ) -> None:
        """Send a new user message with one or more content blocks.

        Starts a new query: ``query_usage`` and ``query_cost`` count from here.

        Args:
            *prompts: One or more content blocks. Strings are converted to
                UserTextPrompt automatically. Pass multiple to combine, e.g.
                ``query(image_prompt, "What's in this image?")``.
            session_id: Session identifier for the message.
            parent_tool_use_id: If responding to a tool use, the tool_use block ID.
            should_query: Whether to query the model for a response. Defaults to True.
            priority: The priority of the message. Defaults to None.
            uuid: ID of the message; the CLI then reports its progress as
                ``CommandLifecycleMessage`` frames and names it in results.
        """
        prompt = prompts[0] if prompts else None
        self._logfire_prompt = str(prompt)
        self.query_usage.reset()
        self.query_cost = 0.0
        await self._send_user_message(
            prompts,
            session_id=session_id,
            parent_tool_use_id=parent_tool_use_id,
            should_query=should_query,
            priority=priority,
            uuid=uuid,
        )

    async def steer(
        self,
        *prompts: str | UserPrompt,
        priority: MessagePriority = "now",
        session_id: str = "default",
    ) -> str:
        """Send a user message into the running query instead of starting a new one.

        ``query_usage`` and ``query_cost`` keep counting the running query. With
        ``"now"`` the CLI takes the message in at once: it ends the cycle that is
        generating (which reports a result of its own) or moves a running foreground
        tool to the background, and works on the message in the same query. ``"later"``
        waits for the running cycle (e.g. while a permission request is open).

        Args:
            *prompts: Content blocks of the message (strings become text blocks).
            priority: When the CLI takes the message in.
            session_id: Session identifier for the message.

        Returns:
            The message's uuid, which ``CommandLifecycleMessage.command_uuid`` and the
            results' ``user_message_uuids`` refer to.
        """
        message_uuid = str(uuid4())
        await self._send_user_message(
            prompts, session_id=session_id, priority=priority, uuid=message_uuid
        )
        return message_uuid

    async def _send_user_message(
        self,
        prompts: tuple[str | UserPrompt, ...],
        *,
        session_id: str,
        parent_tool_use_id: str | None = None,
        should_query: bool = True,
        priority: MessagePriority | None = None,
        uuid: str | None = None,
    ) -> None:
        self._ensure_connected()
        if not self._query:
            raise CLIConnectionError("Not connected. Call connect() first.")
        if not prompts:
            raise ValueError("At least one prompt is required")
        # Collect content blocks
        blocks = [UserTextPrompt(text=p) if isinstance(p, str) else p for p in prompts]
        # message_content = [b.to_content_block() for b in blocks]
        # wire_message = UserMessage(
        #     parent_tool_use_id=parent_tool_use_id,
        #     session_id=session_id,
        #     message=MessageParam(content=message_content),
        # )
        message_content = [cast(dict[str, Any], b.to_content_block()) for b in blocks]
        wire_message = {
            "type": "user",
            "message": {"role": "user", "content": message_content},
            "parent_tool_use_id": parent_tool_use_id,
            "session_id": session_id,
            "shouldQuery": should_query,
            "priority": priority,
        }
        if uuid is not None:
            wire_message["uuid"] = uuid
        if self.options.verbatim_prompts:
            wire_message["client_composed"] = True
        await self._query.write_json(wire_message)

    async def interrupt(self, *, cancel_queued: bool = False) -> SDKControlInterruptResponse | None:
        """Send interrupt signal (only works with streaming mode).

        Args:
            cancel_queued: Also cancel queued (not yet started) user messages.

        Returns:
            Which queued messages are still queued / were cancelled
            (None on CLIs that don't report it).
        """
        query = self._ensure_connected()
        request = SDKControlInterruptRequest(cancel_queued=cancel_queued or None)
        result = await query._send_control_request(request)
        return SDKControlInterruptResponse.model_validate(result) if result else None

    async def set_permission_mode(
        self, mode: PermissionMode
    ) -> SDKControlSetPermissionModeResponse | None:
        """Change permission mode during conversation (only works with streaming mode).

        Args:
            mode: The permission mode to set. Valid options:
                - 'default': CLI prompts for dangerous tools
                - 'acceptEdits': Auto-accept file edits
                - 'plan': Plan mode for planning tasks
                - 'bypassPermissions': Allow all tools (use with caution)

        Returns:
            The mode now in effect (it can differ from ``mode``), or None if the
            CLI answered without a payload (before Claude Code 2.1.332).
        """
        query = self._ensure_connected()
        request = SDKControlSetPermissionModeRequest(mode=mode)
        result = await query._send_control_request(request)
        return SDKControlSetPermissionModeResponse.model_validate(result) if result else None

    async def set_model(self, model: str | None = None) -> None:
        """Change the AI model during conversation (only works with streaming mode).

        Args:
            model: The model to use, or None to use default. Example: 'claude-sonnet-4-5'
        """
        query = self._ensure_connected()
        request = SDKControlSetModelRequest(model=model)
        await query._send_control_request(request)

    async def cancel_async_message(self, message_uuid: str) -> None:
        """Drop a pending async user message from the command queue by uuid."""
        query = self._ensure_connected()
        request = SDKControlCancelAsyncMessageRequest(message_uuid=message_uuid)
        await query._send_control_request(request)

    async def stop_task(self, task_id: str) -> None:
        """Stop a running task."""
        query = self._ensure_connected()
        request = SDKControlStopTaskRequest(task_id=task_id)
        await query._send_control_request(request)

    async def rewind_files(self, user_message_id: str) -> None:
        """Rewind tracked files to their state at a specific user message.

        Requires:
            - `enable_file_checkpointing=True` to track file changes
            - `extra_args={"replay-user-messages": None}` to receive UserMessage
              objects with `uuid` in the response stream

        Args:
            user_message_id: UUID of the user message to rewind to. This should be
                the `uuid` field from a `UserMessage` received during the conversation.

        Example:
            ```python
            options = ClaudeAgentOptions(
                enable_file_checkpointing=True,
                extra_args={"replay-user-messages": None},
            )
            async with ClaudeSDKClient(options) as client:
                await client.query("Make some changes to my files")
                async for msg in client.receive_response():
                    if isinstance(msg, UserMessage) and msg.uuid:
                        checkpoint_id = msg.uuid  # Save this for later

                # Later, rewind to that point
                await client.rewind_files(checkpoint_id)
            ```
        """
        query = self._ensure_connected()
        req = SDKControlRewindFilesRequest(user_message_id=user_message_id)
        await query._send_control_request(req)

    async def seed_read_state(self, path: str, mtime: int) -> None:
        """Seed the CLI's readFileState cache with a path+mtime entry.

        Use when the client observed a Read that has since been removed from context
        (e.g. by snip), so a subsequent Edit won't fail "file not read yet".
        If the file changed on disk since the given mtime, the seed is skipped
        and Edit will correctly require a fresh Read.

        Args:
            path: Path to the file that was previously Read
            mtime: File mtime (floored ms) at the time of the observed Read
        """
        query = self._ensure_connected()
        req = SDKControlSeedReadStateRequest(path=path, mtime=mtime)
        await query._send_control_request(req)

    async def get_mcp_status(self) -> list[McpServerStatusEntry]:
        """Get current MCP server connection status.

        Returns:
            Validated MCP status response containing server statuses,
            configurations, tools, and connection information.
        """
        query = self._ensure_connected()
        request = SDKControlMcpStatusRequest()
        result = await query._send_control_request(request)
        response = McpStatusResponse.model_validate(result)
        return response.mcp_servers

    async def set_mcp_servers(
        self, servers: dict[str, ExternalMcpServerConfig]
    ) -> McpSetServersResult:
        """Add, replace, or remove MCP servers dynamically mid-session.

        Allows dynamic registration of MCP servers without restarting the session.
        Pass an empty dict to remove all dynamic servers.

        The server name is automatically injected from the dict key into each
        config, so callers don't need to specify it redundantly.

        Args:
            servers: Dictionary mapping server names to server configurations.
                Values are typed MCP server configs (McpStdioServerConfig,
                McpSSEServerConfig, McpHttpServerConfig, or McpSdkServerConfig).

        Returns:
            Dictionary with results:
            - 'added': List of server names that were added
            - 'removed': List of server names that were removed
            - 'errors': Dict mapping server names to error messages (if any)
        """
        query = self._ensure_connected()
        request = SDKControlMcpSetServersRequest(servers=servers)
        result = await query._send_control_request(request)
        return McpSetServersResult.model_validate(result)

    async def mcp_reconnect(self, server_name: str) -> None:
        """Reconnect to an MCP server."""
        query = self._ensure_connected()
        request = SDKControlMcpReconnectRequest(server_name=server_name)
        await query._send_control_request(request)

    async def mcp_toggle(self, server_name: str, *, enabled: bool) -> None:
        """Enable or disable an MCP server."""
        query = self._ensure_connected()
        request = SDKControlMcpToggleRequest(server_name=server_name, enabled=enabled)
        await query._send_control_request(request)

    async def generate_session_title(
        self, description: str, *, persist: bool = False, timeout: float | None = 120.0
    ) -> str | None:
        """Generate a session title from ``description`` with the CLI's title model.

        Args:
            description: Text to title (the CLI reads its trailing ~1000 characters).
            persist: Store it as the current session's title; a session that has a title
                already returns that one.
            timeout: Seconds to wait for the model (None: no limit).

        Returns:
            The title, or None when the text is too short to title.
        """
        query = self._ensure_connected()
        request = SDKControlGenerateSessionTitleRequest(description=description, persist=persist)
        result = await query._send_control_request(request, timeout=timeout)
        title = (result or {}).get("title")
        return title if isinstance(title, str) and title else None

    async def end_session(self) -> None:
        """End the current session."""
        query = self._ensure_connected()
        request = SDKControlEndSessionRequest()
        await query._send_control_request(request)

    async def remote_control(self, *, enabled: bool) -> RemoteControlResponse | None:
        """Toggle the remote control REPL bridge for external session access.

        When enabled, starts a bridge that allows remote clients to send prompts,
        permission responses, interrupts, and model changes into the session.

        Returns:
            A ``RemoteControlResponse`` with session URLs and environment ID
            when enabling, or ``None`` when disabling.
        """
        query = self._ensure_connected()
        req = SDKControlRemoteControlRequest(enabled=enabled)
        result = await query._send_control_request(req)
        if not result:
            return None
        return RemoteControlResponse.model_validate(result)

    async def apply_flag_settings(self, settings: ClaudeCodeSettings) -> None:
        """Apply runtime settings overrides without restarting the session.

        Flag settings are an in-memory settings source that gets merged with
        other sources (user, project, etc.) to produce the effective settings.

        Args:
            settings: Settings to apply. Only fields that were set explicitly (and are
                not None) are sent: defaults would override every other settings source.
        """
        query = self._ensure_connected()
        serialized = settings.model_dump(by_alias=True, exclude_unset=True, exclude_none=True)
        req = SDKControlApplyFlagSettingsRequest(settings=serialized)
        await query._send_control_request(req)

    async def get_settings(self) -> GetSettingsResponse:
        """Get the effective merged settings and raw per-source settings."""
        query = self._ensure_connected()
        request = SDKControlGetSettingsRequest()
        result = await query._send_control_request(request)
        return GetSettingsResponse.model_validate(result)

    async def get_context_usage(
        self, detail: Literal["summary", "full"] | None = None
    ) -> SDKControlGetContextUsageResponse:
        """Get a breakdown of current context window usage by category."""
        query = self._ensure_connected()
        request = SDKControlGetContextUsageRequest(detail=detail)
        result = await query._send_control_request(request)
        return SDKControlGetContextUsageResponse.model_validate(result)

    # async def get_session_cost(self) -> SDKControlGetSessionCostResponse:
    #     """Get the formatted session cost summary (the same text as /usage)."""
    #     query = self._ensure_connected()
    #     request = SDKControlGetSessionCostRequest()
    #     result = await query._send_control_request(request)
    #     return SDKControlGetSessionCostResponse.model_validate(result)

    async def mcp_authenticate(self, server_name: str) -> McpAuthenticateResponse:
        """Trigger OAuth authentication for an MCP server.

        Returns:
            Response indicating whether user action is required and the auth URL if so.
        """
        query = self._ensure_connected()
        req = SDKControlMcpAuthenticateRequest(server_name=server_name)
        result = await query._send_control_request(req)
        return McpAuthenticateResponse.model_validate(result)

    async def mcp_clear_auth(self, server_name: str) -> None:
        """Clear OAuth credentials for an MCP server."""
        query = self._ensure_connected()
        req = SDKControlMcpClearAuthRequest(server_name=server_name)
        await query._send_control_request(req)

    async def mcp_oauth_callback_url(self, server_name: str, callback_url: str) -> None:
        """Provide an OAuth redirect callback URL to complete an MCP server OAuth flow.

        After the user completes browser-based OAuth, call this with the full
        redirect URL (containing the authorization code) to finish the flow.
        """
        query = self._ensure_connected()
        req = SDKControlMcpOAuthCallbackUrlRequest(
            server_name=server_name, callback_url=callback_url
        )
        await query._send_control_request(req)

    async def claude_oauth_wait_for_completion(
        self, *, timeout: float | None = None
    ) -> ClaudeOAuthWaitForCompletionResponse:
        """Wait for an in-progress Claude OAuth flow to complete.

        Args:
            timeout: Seconds to wait for the user to finish the browser login
                (None, the default: no limit).

        Returns:
            Account details (email, organization, subscriptionType, etc.).
        """
        query = self._ensure_connected()
        req = SDKControlClaudeOAuthWaitForCompletionRequest()
        data = await query._send_control_request(req, timeout=timeout)
        return ClaudeOAuthWaitForCompletionResponse.model_validate(data)

    async def side_question(
        self, question: str, *, timeout: float | None = 600.0
    ) -> SideQuestionResponse:
        """Send a side question to the model using the current conversation context.

        The model answers the question without it being added to the main
        conversation history.

        Args:
            question: The question to ask the model.
            timeout: Seconds to wait for the answer (None: no limit).

        Returns:
            The model's answer, or None if no context was available.
        """
        query = self._ensure_connected()
        req = SDKControlSideQuestionRequest(question=question)
        data = await query._send_control_request(req, timeout=timeout)
        return SideQuestionResponse.model_validate(data)

    async def channel_enable(self, server_name: str) -> None:
        """Enable MCP channel notifications for a marketplace plugin server."""
        query = self._ensure_connected()
        req = SDKControlChannelEnableRequest(server_name=server_name)
        await query._send_control_request(req)

    async def set_max_thinking_tokens(
        self,
        max_thinking_tokens: int | None,
        thinking_display: Literal["summarized", "omitted", "highlights"] | None = None,
    ) -> None:
        """Set the maximum number of thinking tokens (and optionally the display mode)."""
        query = self._ensure_connected()
        request = SDKControlSetMaxThinkingTokensRequest(
            max_thinking_tokens=max_thinking_tokens, thinking_display=thinking_display
        )
        await query._send_control_request(request)

    async def background_tasks(self, tool_use_id: str | None = None) -> bool:
        """Move running foreground tasks (or a single tool use) to the background.

        Returns:
            Whether anything was backgrounded.
        """
        query = self._ensure_connected()
        request = SDKControlBackgroundTasksRequest(tool_use_id=tool_use_id)
        result = await query._send_control_request(request)
        return bool((result or {}).get("backgrounded", True))

    async def get_task_output(self, task_id: str) -> SDKControlGetTaskOutputResponse:
        """Read the output collected so far for a background task."""
        query = self._ensure_connected()
        request = SDKControlGetTaskOutputRequest(task_id=task_id)
        result = await query._send_control_request(request)
        return SDKControlGetTaskOutputResponse.model_validate(result)

    async def get_usage(self, *, skip_behaviors: bool = True) -> SDKControlGetUsageResponse:
        """Get session usage and plan rate-limit windows (experimental, shape may change).

        Args:
            skip_behaviors: Skip the (slow) scan of local transcripts that fills
                ``behaviors``.
        """
        query = self._ensure_connected()
        request = SDKControlGetUsageRequest(skip_behaviors=skip_behaviors or None)
        result = await query._send_control_request(request)
        return SDKControlGetUsageResponse.model_validate(result)

    async def get_binary_version(self) -> dict[str, Any]:
        """Get version info of the running Claude Code binary."""
        query = self._ensure_connected()
        return await query._send_control_request(SDKControlGetBinaryVersionRequest())

    async def list_models(self) -> list[ClaudeCodeModelInfo]:
        """Fetch the list of available models from the CLI."""
        query = self._ensure_connected()
        result = await query._send_control_request(SDKControlListModelsRequest())
        return [ClaudeCodeModelInfo.model_validate(m) for m in (result or {}).get("models", [])]

    async def reload_skills(self) -> list[ClaudeCodeCommandInfo]:
        """Re-scan skills from disk and return the refreshed skill list."""
        query = self._ensure_connected()
        result = await query._send_control_request(SDKControlReloadSkillsRequest())
        return SDKControlReloadSkillsResponse.model_validate(result).skills

    async def reload_output_styles(self) -> list[str]:
        """Re-scan output styles from disk and return the available style names."""
        query = self._ensure_connected()
        result = await query._send_control_request(SDKControlReloadOutputStylesRequest())
        return SDKControlReloadOutputStylesResponse.model_validate(result).available_output_styles

    async def read_mcp_resource(
        self, server_name: str, uri: str
    ) -> SDKControlMcpReadResourceResponse:
        """Read a resource from a connected MCP server."""
        query = self._ensure_connected()
        request = SDKControlMcpReadResourceRequest(server_name=server_name, uri=uri)
        result = await query._send_control_request(request)
        return SDKControlMcpReadResourceResponse.model_validate(result)

    async def update_settings(
        self,
        source: Literal["localSettings", "userSettings", "projectConfig"],
        settings: dict[str, Any],
    ) -> None:
        """Persist settings through the CLI's own writer.

        ``localSettings`` takes ``outputStyle``, ``userSettings`` takes ``effortLevel``, and
        ``projectConfig`` (the project's entry in ``~/.claude.json``) takes
        ``hasClaudeMdExternalIncludesApproved`` (``"true"`` / ``"false"``). String values only.
        """
        query = self._ensure_connected()
        request = SDKControlUpdateSettingsRequest(source=source, settings=settings)
        await query._send_control_request(request)

    async def list_permission_rules(self) -> dict[str, Any]:
        """List the effective permission rules (raw ``state`` payload)."""
        query = self._ensure_connected()
        result = await query._send_control_request(SDKControlListPermissionRulesRequest())
        state: dict[str, Any] = (result or {}).get("state", {})
        return state

    async def register_repo_root(
        self,
        directory: str | Path,
        *,
        reload_claude_md: bool | None = None,
        reload_plugins: bool | None = None,
        reload_skills: bool | None = None,
    ) -> None:
        """Register an additional repository root for the session (like /add-dir)."""
        query = self._ensure_connected()
        request = SDKControlRegisterRepoRootRequest(
            directory=str(directory),
            reload_claude_md=reload_claude_md,
            reload_plugins=reload_plugins,
            reload_skills=reload_skills,
        )
        await query._send_control_request(request)

    async def get_hooks_listing(self) -> dict[str, Any]:
        """Get the listing of configured hooks (same data as /hooks)."""
        query = self._ensure_connected()
        return await query._send_control_request(SDKControlGetHooksListingRequest())

    async def supported_agents(self) -> list[ClaudeCodeAgentInfo]:
        """Get the list of available subagents for the current session.

        Returns:
            List of available agents with their names, descriptions, and configuration.
        """
        if self._initialization_result is None:
            raise RuntimeError("Not initialized. Call connect() first.")
        return self._initialization_result.agents

    async def get_file(self, path: str, max_bytes: int | None = None) -> SDKControlReadFileResponse:
        """Get the contents of a file from the server.

        Args:
            path: Path to the file to read
            max_bytes: Maximum number of bytes to read (default: None, no limit)

        Returns:
            The file contents and metadata
        """
        query = self._ensure_connected()
        request = SDKControlReadFileRequest(path=path, max_bytes=max_bytes)
        result = await query._send_control_request(request)
        return SDKControlReadFileResponse.model_validate(result)

    async def call_tool(
        self,
        tool: str,
        arguments: dict[str, Any] | None = None,
        *,
        timeout: float | None = 600.0,
    ) -> Any:
        """Call a tool on the server.

        Args:
            tool: The name of the tool to call
            arguments: Optional dictionary of arguments for the tool
            timeout: Seconds to wait for the tool's result (None: no limit)

        Returns:
            The result of the tool call
        """
        query = self._ensure_connected()
        request = SDKControlMcpCallRequest(tool=tool, arguments=arguments)
        return await query._send_control_request(request, timeout=timeout)

    async def get_server_info(self) -> ClaudeCodeServerInfo | None:
        """Get server initialization info including available commands and output styles.

        Returns initialization information from the Claude Code server including:
        - Available commands (slash commands, system commands, etc.)
        - Current and available output styles
        - Server capabilities

        Returns:
            Parsed server info, or None if not yet initialized
        """
        return self._initialization_result

    async def receive_response_instrumented(self) -> AsyncIterator[Message]:
        from logfire import Logfire
        from logfire._internal.integrations.llm_providers.semconv import (
            INPUT_MESSAGES,
            OPERATION_NAME,
            PROVIDER_NAME,
            REQUEST_MODEL,
            RESPONSE_MODEL,
            SYSTEM,
            SYSTEM_INSTRUCTIONS,
            ChatMessage,
            TextPart,
        )
        from logfire._internal.utils import handle_internal_errors

        from clawd_code_sdk.instrumentation import ConversationState, record_result
        from clawd_code_sdk.models.content_blocks import ToolResultBlock, ToolUseBlock

        logfire_instance = Logfire()
        logfire_claude = logfire_instance.with_settings(custom_scope_suffix="clawd_code_sdk")

        input_messages: list[ChatMessage] = []
        if prompt := self._logfire_prompt:
            part = TextPart(type="text", content=prompt)
            input_messages = [ChatMessage(role="user", parts=[part])]

        span_data: dict[str, Any] = {
            OPERATION_NAME: "invoke_agent",
            PROVIDER_NAME: "anthropic",
            SYSTEM: "anthropic",
        }
        if input_messages:
            span_data[INPUT_MESSAGES] = input_messages
        if self.options and (system_prompt := self.options.system_prompt):
            text = str(system_prompt)
            span_data[SYSTEM_INSTRUCTIONS] = [TextPart(type="text", content=text)]

        with logfire_claude.span("invoke_agent", **span_data) as root_span:
            state = ConversationState(
                logfire=logfire_claude,
                root_span=root_span,
                input_messages=input_messages,
                system_instructions=span_data.get(SYSTEM_INSTRUCTIONS),
            )
            # Open the first chat span now — the LLM call starts at query time.
            state.open_chat_span()

            try:
                async for msg in self.receive_response():
                    with handle_internal_errors:  # ty:ignore[invalid-context-manager]
                        match msg:
                            case AssistantMessage():
                                state.handle_assistant_message(msg)
                                # Open tool spans for any tool_use blocks.
                                tool_blocks = [
                                    b for b in msg.content if isinstance(b, ToolUseBlock)
                                ]
                                state.open_tool_spans(tool_blocks)
                            case UserMessage():
                                # Close tool spans from tool results before
                                # opening the next chat span.
                                content = msg.message.content
                                if isinstance(content, (list, tuple)):
                                    result_blocks = [
                                        b for b in content if isinstance(b, ToolResultBlock)
                                    ]
                                    state.close_tool_spans(result_blocks)
                                state.handle_user_message()
                            case ResultSuccessMessage() | ResultErrorMessage():
                                record_result(root_span, msg)
                                if state.model:
                                    root_span.set_attribute(REQUEST_MODEL, state.model)
                                    root_span.set_attribute(RESPONSE_MODEL, state.model)
                            case _:
                                pass
                    yield msg
            finally:
                state.close()

    async def receive_response(self) -> AsyncIterator[Message]:
        """Receive messages from Claude until the response is complete.

        This async iterator yields all messages in sequence and automatically
        terminates when the session transitions to ``idle`` state — the
        authoritative signal that the CLI has fully finished its turn
        (held-back results flushed, background agent loops exited).

        **Stopping Behavior:**
        - Yields each message as it's received
        - Terminates after yielding a ``SessionStateChangedMessage`` with
          ``state='idle'``
        - The final message in the collected list will always be the idle
          state-change message

        **Background work:** the session stays ``running`` while a background sub-agent
        runs, so the response goes on past the ``ResultMessage`` of the turn that
        started it, up to the result of the turn that handles its outcome. Break at the
        first ``ResultMessage`` to not wait. A background shell command does not keep
        the session running.

        Yields:
            Message: Each message received

        Note:
            To collect all messages: `messages = [msg async for msg in client.receive_response()]`
        """
        async for message in self.receive_messages():
            yield message
            if isinstance(message, SessionStateChangedMessage) and message.state == "idle":
                return

    async def disconnect(self) -> None:
        """Disconnect from Claude.

        Claude Code gets 5 seconds to exit once its input is closed. If it is still
        working then, it is stopped, its unfinished work is lost and a warning is logged:
        read ``receive_response()`` to its end first to let background sub-agents finish.
        """
        if self._query:
            await self._query.close()
            self._query = None

    @classmethod
    async def one_shot(
        cls,
        *prompts: str | UserPrompt,
        options: ClaudeAgentOptions | None = None,
        transport: Transport | None = None,
    ) -> AsyncIterator[Message]:
        """One-shot query convenience method.

        Args:
            *prompts: One or more content blocks to send.
            options: Optional configuration.
            transport: Optional transport implementation override.

        Yields:
            Messages from the conversation
        """
        client = cls(options=options, transport=transport)
        try:
            await client.connect()
            await client.query(*prompts)
            async for message in client.receive_response():
                yield message
        finally:
            await client.disconnect()

    async def __aenter__(self) -> Self:
        """Enter async context - automatically connects with empty stream for interactive use."""
        await self.connect()
        return self

    async def __aexit__(self, *args: object) -> None:
        """Exit async context - always disconnects."""
        await self.disconnect()


if __name__ == "__main__":
    import asyncio

    from clawd_code_sdk.models import ThinkingConfigAdaptive

    os.environ["ANTHROPIC_API_KEY"] = ""

    async def main() -> None:
        opts = ClaudeAgentOptions(thinking=ThinkingConfigAdaptive())
        client = ClaudeSDKClient(opts)
        await client.connect()
        await client.query("ultrathink")
        async for msg in client.receive_response():
            print(msg)
        await client.query("/compact")
        async for msg in client.receive_response():
            print(msg)

    asyncio.run(main())
