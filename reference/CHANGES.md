# SDK reference changes: 0.3.332 → 0.3.337

## sdk.d.ts

### Added (2)

- `type InterruptHookInput`
    - `hook_event_name:'Interrupt'`
    - `source:'user'|'session'|'system'`
    - `reason:'stop'|'permission_denied'|'rewind'|'other'`
    - `via?:'terminal'|'client'`
- `type SDKControlMcpStatusResponse`
    - `mcpServers:coreTypes.McpServerStatus[]`

### Changed (11)

- `const HOOK_EVENTS`
    - old: `export declare const HOOK_EVENTS:readonly['PreToolUse','PostToolUse','PostToolUseFailure','PostToolBatch','Notification','UserPromptSubmit','UserPromptExpansion','SessionStart','SessionEnd','Stop','StopFailure','SubagentStart','SubagentStop','PreCompact','PostCompact','PreModelSwitch','PostModelSwi…`
    - new: `export declare const HOOK_EVENTS:readonly['PreToolUse','PostToolUse','PostToolUseFailure','PostToolBatch','Notification','UserPromptSubmit','UserPromptExpansion','SessionStart','SessionEnd','Stop','StopFailure','Interrupt','SubagentStart','SubagentStop','PreCompact','PostCompact','PreModelSwitch','…`
- `type HookEvent`
    - `+` `'Interrupt'`
- `type HookInput`
    - `+` `InterruptHookInput`
- `type McpServerProvenance`
    - `+` `built_in?:true`
- `type PermissionDecisionClassification`
    - `+` `'config'`
- `type SDKControlGetUsageResponse`
    - `~` `rate_limits:{five_hour?:{utilization:number|null;resets_at:string|null;}|null;seven_day?:{utilization:number|null;resets_at:string|null;}|null;seven_day_oauth_…` → `rate_limits:{five_hour?:{utilization:number|null;utilization_precise?:number|null;resets_at:string|null;}|null;seven_day?:{utilization:number|null;utilization_…`
- `type SDKPermissionDenial`
    - `+` `auto_mode_unchecked?:'no_check_in_session'|'no_verdict'`
- `type SDKStartupFailureReason`
    - `+` `'consumer_terms_accept_on_web'`
    - `+` `'consumer_terms_review_in_terminal'`
    - `+` `'org_signin_ended'`
    - `+` `'resume_target_not_found'`
- `type SDKTaskNotificationMessage`
    - `+` `duration_ms?:number`
    - `+` `task_type?:string`
    - `~` `reason?:'worker_restart'` → `reason?:'worker_restart'|'unfinished_at_resume'`
- `type SDKToolProgressMessage`
    - `+` `description?:string`
- `interface Settings`
    - `~` `modelPricing?:{multiplier?:number;overrides?:{[k:string]:{input:number;output:number;cacheRead:number;cacheWrite:number;};};}` → `modelPricing?:{multiplier?:number;overrides?:{[k:string]:{input:number;output:number;cacheRead:number;cacheWrite5m?:number;cacheWrite1h?:number;cacheWrite?:num…`

## sdk-tools.d.ts

### Changed (4)

- `type ArtifactOutput`
    - `+` `{artifacts:{title:string;url:string;favicon?:string;updatedAt?:string;lastViewedAt?:string;rel?:"mine"|"shared";external?:true;role?:"editor"|"commenter"|"read…`
    - `+` `{url:string;path:string;artifact_id?:string;title?:string;version?:string;capabilities?:unknown;stored?:{contract:string;preferredContract?:string;capabilities…`
    - `-` `{artifacts:{title:string;url:string;favicon?:string;updatedAt?:string;rel?:"mine"|"shared";external?:true;role?:"editor"|"commenter"|"reader"|"viewer";outsider…`
    - `-` `{url:string;path:string;artifact_id?:string;title?:string;version?:string;capabilities?:unknown;stored?:{contract:string;preferredContract?:string;capabilities…`
- `interface BashOutput`
    - `~` `gitOperation?:{commit?:{sha:string;kind:"committed"|"amended"|"cherry-picked";branch?:string;};push?:{branch:string;};branch?:{ref:string;action:"merged"|"reba…` → `gitOperation?:{commit?:{sha:string;kind:"committed"|"amended"|"cherry-picked";branch?:string;};push?:{branch:string;};branch?:{ref:string;action:"merged"|"reba…`
- `interface NotebookEditOutput`
    - `+` `old_cell_type?:"code"|"markdown"|"raw"`
- `type ProjectsOutput`
    - `+` `{method:"project_info";notice?:string;name:string;description:string;instructions:string;docs:{path:string;created_at:string|null;}[];files?:{path:string;file_…`
    - `-` `{method:"project_info";notice?:string;local_file?:string;name:string;description:string;instructions:string;docs:{path:string;created_at:string|null;}[];files?…`
