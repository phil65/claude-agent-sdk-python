# SDK reference changes: 0.3.337 → 0.3.341

## sdk.d.ts

### Changed (9)

- `type CanUseTool`
    - old: `export declare type CanUseTool=(toolName:string,input:Record<string,unknown>,options:{signal:AbortSignal;suggestions?:PermissionUpdate[];blockedPath?:string;mcpServer?:{name:string;source:string;};decisionReason?:string;title?:string;displayName?:string;description?:string;defaultToNo?:boolean;supp…`
    - new: `export declare type CanUseTool=(toolName:string,input:Record<string,unknown>,options:{signal:AbortSignal;suggestions?:PermissionUpdate[];blockedPath?:string;mcpServer?:{name:string;source:string;};decisionReason?:string;title?:string;displayName?:string;description?:string;defaultToNo?:boolean;auto…`
- `type Options`
    - `+` `askWhenAutoModeCannotCheck?:boolean`
- `const PublishedSandboxSettingsSchema`
    - old: `declare const PublishedSandboxSettingsSchema:()=>z.ZodObject<{enabled:z.ZodOptional<z.ZodBoolean>;failIfUnavailable:z.ZodOptional<z.ZodBoolean>;autoAllowBashIfSandboxed:z.ZodOptional<z.ZodBoolean>;allowUnsandboxedCommands:z.ZodOptional<z.ZodBoolean>;network:z.ZodOptional<z.ZodObject<{allowedDomains…`
    - new: `declare const PublishedSandboxSettingsSchema:()=>z.ZodObject<{enabled:z.ZodOptional<z.ZodBoolean>;failIfUnavailable:z.ZodOptional<z.ZodBoolean>;autoAllowBashIfSandboxed:z.ZodOptional<z.ZodBoolean>;allowUnsandboxedCommands:z.ZodOptional<z.ZodBoolean>;network:z.ZodOptional<z.ZodObject<{allowedDomains…`
- `type SDKControlInitializeRequest`
    - `+` `askWhenAutoModeCannotCheck?:boolean`
- `type SDKControlInitializeResponse`
    - `+` `resumes_deferred_tool?:true`
- `type SDKControlPermissionRequest`
    - `+` `auto_mode_unchecked?:true`
- `type SDKControlRenameSessionRequest`
    - `~` `source?:'remote'|'host'` → `source?:'remote'|'host'|'model'`
- `const SandboxCredentialsConfigSchema`
    - old: `declare const SandboxCredentialsConfigSchema:()=>z.ZodOptional<z.ZodObject<{files:z.ZodOptional<z.ZodArray<z.ZodPreprocess<z.ZodObject<{path:z.ZodString;mode:z.ZodEnum<{deny:"deny";mask:"mask";}>;extract:z.ZodOptional<z.ZodString>;onExtractNoMatch:z.ZodOptional<z.ZodEnum<{deny:"deny";error:"error";…`
    - new: `declare const SandboxCredentialsConfigSchema:()=>z.ZodOptional<z.ZodObject<{preset:z.ZodOptional<z.ZodEnum<{none:"none";standard:"standard";}>>;files:z.ZodOptional<z.ZodArray<z.ZodPreprocess<z.ZodObject<{path:z.ZodString;mode:z.ZodEnum<{deny:"deny";mask:"mask";}>;extract:z.ZodOptional<z.ZodString>;…`
- `interface Settings`
    - `+` `customHeadersHelper?:string`
    - `+` `lockedEffortLevel?:'low'|'medium'|'high'|'xhigh'`
    - `~` `sandbox?:{enabled?:boolean;failIfUnavailable?:boolean;autoAllowBashIfSandboxed?:boolean;allowUnsandboxedCommands?:boolean;network?:{allowedDomains?:string[];de…` → `sandbox?:{enabled?:boolean;failIfUnavailable?:boolean;autoAllowBashIfSandboxed?:boolean;allowUnsandboxedCommands?:boolean;network?:{allowedDomains?:string[];de…`

## sdk-tools.d.ts

### Removed (2)

- `interface ClaudeDesignInput`
- `interface ClaudeDesignOutput`

### Changed (6)

- `interface BashInput`
    - `+` `allowed_domains?:string[]`
- `interface MonitorInput`
    - `+` `allowed_domains?:string[]`
- `type ProjectsOutput`
    - `+` `{method:"project_info";notice?:string;dates_notice?:string;name:string;description:string;instructions:string;docs:{path:string;created_at:string|null;updated_…`
    - `+` `{method:"project_read";notice?:string;path:string;file_kind?:string;content?:string;local_file?:string;created_at:string|null;updated_at?:string;dates_notice?:…`
    - `+` `{method:"project_search";notice?:string;rag:boolean;hits?:{name?:string;doc_uuid?:string;text?:string;updated_at?:string;image_attached?:boolean;page?:number;}…`
    - `-` `{method:"project_info";notice?:string;name:string;description:string;instructions:string;docs:{path:string;created_at:string|null;}[];files?:{path:string;file_…`
    - `-` `{method:"project_read";notice?:string;path:string;file_kind?:string;content?:string;local_file?:string;created_at:string|null;}`
    - `-` `{method:"project_search";notice?:string;rag:boolean;hits?:{name?:string;doc_uuid?:string;text?:string;image_attached?:boolean;page?:number;}[];docs?:string[];}`
- `interface ReadMcpResourceDirOutput`
    - `+` `leftOut?:number`
- `type ToolInputSchemas`
    - `-` `ClaudeDesignInput`
- `type ToolOutputSchemas`
    - `-` `ClaudeDesignOutput`
