# Subagent Stream Behavior

How the Claude Code CLI emits messages when subagents are invoked via the `Agent` tool.

## Stream architecture

```
CLI subprocess  ──stdout──▶  _read_messages()  ──▶  MemoryObjectStream(∞)  ──▶  receive_messages()
```

All messages — main agent, foreground subagents, background tasks — go through
a single stream. `receive_response()` stops when the session is `idle`
(`SessionStateChangedMessage`), not at the first `ResultMessage`.

## Foreground subagent (`background=False` or omitted)

The subagent runs synchronously within the main agent's turn. Its individual
tool calls and results are fully visible on the stream, tagged with
`parent_tool_use_id` linking them back to the `Agent` tool call.

```
AssistantMessage          tool_use: Agent {subagent_type, prompt}
TaskStartedSystemMessage  task_id, task_type: "local_agent"
UserMessage               subagent's prompt text (parent_tool_use_id set)
                          ┌─────────────────────────────────────────────┐
                          │  Subagent's inner loop (fully visible):     │
                          │                                             │
AssistantMessage          │  tool_use: Bash {command: "echo DONE"}      │
                          │  (parent_tool_use_id set)                   │
UserMessage               │  tool_result: "DONE"                        │
                          │  (parent_tool_use_id set)                   │
                          │  ... more tool calls if needed ...          │
                          └─────────────────────────────────────────────┘
UserMessage               Agent tool result:
                            tool_use_result.status: "completed"
                            tool_use_result.content: subagent's final output
                            tool_use_result.usage: full token breakdown
AssistantMessage          main agent's response incorporating the result
ResultSuccessMessage      single result for the whole turn
```

Key properties:
- Subagent messages carry `parent_tool_use_id` → can be correlated to the Agent call
- Every tool call and result from the subagent is streamed individually
- Full usage breakdown (per-token, per-tier) in the final `tool_use_result`

## Background subagent (`run_in_background: true`)

The subagent runs concurrently. The turn that launched it ends with a `ResultMessage` of its
own, but the session stays `running`. When the subagent finishes, the CLI starts another turn
in which the main agent handles the outcome. The subagent's inner workings are opaque.
Checked with CLI 2.1.357:

```
SessionStateChanged       state: "running"
AssistantMessage          tool_use: Agent {subagent_type, prompt, run_in_background: true}
BackgroundTasksChanged    tasks: [the subagent]
TaskStartedSystemMessage  task_id, task_type: "local_agent"
UserMessage               tool_result:
                            tool_use_result.status: "async_launched"
                            tool_use_result.outputFile: /tmp/.../tasks/<id>.output
AssistantMessage          main agent's immediate response (e.g. "DISPATCHED")
ResultSuccessMessage      result of the launching turn

                          ... subagent runs (no individual messages visible) ...

TaskProgressSystemMessage aggregate stats:
                            description, last_tool_name
                            usage: {total_tokens, tool_uses, duration_ms}
TaskNotificationSystemMessage
                          task_id, status: "completed"
                          summary: one-line text
                          usage: {total_tokens, tool_uses, duration_ms}
BackgroundTasksChanged    tasks: []
InitSystemMessage         new turn (main agent processes the completion)
AssistantMessage          main agent's response to the task result
ResultSuccessMessage      result of that turn
SessionStateChanged       state: "idle"   ◀── receive_response() ends here
```

Key properties:
- No `parent_tool_use_id` on messages after the initial launch
- No individual tool calls or results from the subagent
- Only aggregate usage stats (`total_tokens`, `tool_uses` count, `duration_ms`)
- `last_tool_name` in TaskProgress is the only hint at what the subagent did
- The `outputFile` path can be read for the subagent's detailed output

`receive_response()` reads through both results, which is what the Python SDK of Anthropic does
with `wait_for_background_agents=True`. To not wait, break at the first `ResultMessage`; the
later turn then shows up in the next read. A client that disconnects while the subagent still
runs stops it: `disconnect()` waits 5 seconds, then stops the CLI and logs a warning.

A background shell command (`Bash` with `run_in_background`) does not keep the session running.

## Foreground vs background summary

| Aspect | Foreground | Background |
|---|---|---|
| Subagent tool calls visible | Yes (full AssistantMessage) | No |
| Subagent tool results visible | Yes (UserMessage) | No |
| `parent_tool_use_id` on messages | Yes | No (only on initial launch) |
| Progress/notification messages | No | Yes (TaskProgress, TaskNotification) |
| How result arrives | UserMessage with `tool_use_result` | TaskNotificationSystemMessage with summary |
| Usage detail | Full token breakdown | Aggregate totals only |
| ResultMessages up to `idle` | 1 | 2 (launching turn, follow-up turn) |
