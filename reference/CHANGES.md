# SDK reference changes: 0.3.341 → 0.3.345

## sdk.d.ts

### Changed (11)

- `type BaseHookInput`
    - `+` `context_window?:{context_window_size:number;}`
    - `+` `model?:string`
- `type Options`
    - `+` `settingsDelivery?:'argv'|'initialize'`
- `const PublishedSandboxSettingsSchema`
    - old: `declare const PublishedSandboxSettingsSchema:()=>z.ZodObject<{enabled:z.ZodOptional<z.ZodBoolean>;failIfUnavailable:z.ZodOptional<z.ZodBoolean>;autoAllowBashIfSandboxed:z.ZodOptional<z.ZodBoolean>;allowUnsandboxedCommands:z.ZodOptional<z.ZodBoolean>;network:z.ZodOptional<z.ZodObject<{allowedDomains…`
    - new: `declare const PublishedSandboxSettingsSchema:()=>z.ZodObject<{enabled:z.ZodOptional<z.ZodBoolean>;failIfUnavailable:z.ZodOptional<z.ZodBoolean>;autoAllowBashIfSandboxed:z.ZodOptional<z.ZodBoolean>;allowUnsandboxedCommands:z.ZodOptional<z.ZodBoolean>;network:z.ZodOptional<z.ZodObject<{allowedDomains…`
- `type ResolveSettingsOptions`
    - `+` `readRegistryPolicy?:()=>{hklm:string|null;hkcu:string|null;}|undefined`
- `type SDKControlInitializeRequest`
    - `+` `settings?:Record<string,unknown>`
- `type SDKControlInitializeResponse`
    - `+` `settings_applied?:boolean`
- `type SDKControlPermissionRequest`
    - `+` `non_blocking?:true`
- `type SDKControlUpdateSettingsRequest`
    - `~` `source:'localSettings'|'userSettings'` → `source:'localSettings'|'userSettings'|'projectConfig'`
- `type SDKPermissionDenial`
    - `~` `auto_mode_unchecked?:'no_check_in_session'|'no_verdict'` → `auto_mode_unchecked?:'no_check_in_session'|'no_verdict'|'nobody_to_ask'`
- `interface Settings`
    - `~` `permissions?:{allow?:string[];deny?:string[];ask?:string[];defaultMode?:'acceptEdits'|'auto'|'bypassPermissions'|'default'|'dontAsk'|'plan';disableBypassPermis…` → `permissions?:{allow?:string[];deny?:string[];ask?:string[];defaultMode?:'acceptEdits'|'auto'|'bypassPermissions'|'default'|'dontAsk'|'plan';disableBypassPermis…`
    - `~` `sandbox?:{enabled?:boolean;failIfUnavailable?:boolean;autoAllowBashIfSandboxed?:boolean;allowUnsandboxedCommands?:boolean;network?:{allowedDomains?:string[];de…` → `sandbox?:{enabled?:boolean;failIfUnavailable?:boolean;autoAllowBashIfSandboxed?:boolean;allowUnsandboxedCommands?:boolean;network?:{allowedDomains?:string[];de…`
- `type TerminalReason`
    - `+` `'five_hour_line_reached'`

## sdk-tools.d.ts

_No declaration changes._
