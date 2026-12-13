# SDK reference changes: 0.3.345 → 0.3.346

## sdk.d.ts

### Changed (2)

- `const PublishedSandboxSettingsSchema`
    - old: `declare const PublishedSandboxSettingsSchema:()=>z.ZodObject<{enabled:z.ZodOptional<z.ZodBoolean>;failIfUnavailable:z.ZodOptional<z.ZodBoolean>;autoAllowBashIfSandboxed:z.ZodOptional<z.ZodBoolean>;allowUnsandboxedCommands:z.ZodOptional<z.ZodBoolean>;network:z.ZodOptional<z.ZodObject<{allowedDomains…`
    - new: `declare const PublishedSandboxSettingsSchema:()=>z.ZodObject<{enabled:z.ZodOptional<z.ZodBoolean>;failIfUnavailable:z.ZodOptional<z.ZodBoolean>;autoAllowBashIfSandboxed:z.ZodOptional<z.ZodBoolean>;allowUnsandboxedCommands:z.ZodOptional<z.ZodBoolean>;network:z.ZodOptional<z.ZodObject<{allowedDomains…`
- `interface Settings`
    - `~` `sandbox?:{enabled?:boolean;failIfUnavailable?:boolean;autoAllowBashIfSandboxed?:boolean;allowUnsandboxedCommands?:boolean;network?:{allowedDomains?:string[];de…` → `sandbox?:{enabled?:boolean;failIfUnavailable?:boolean;autoAllowBashIfSandboxed?:boolean;allowUnsandboxedCommands?:boolean;network?:{allowedDomains?:string[];de…`

## sdk-tools.d.ts

### Changed (2)

- `type FileReadOutput`
    - `+` `{type:"notebook";file:{filePath:string;cells:unknown[];part?:{firstCell:number;totalCells:number;};};}`
    - `+` `{type:"text";file:{filePath:string;content:string;numLines:number;startLine:number;totalLines:number;truncatedByTokenCap?:boolean;notText?:"utf16be"|"utf32le"|…`
    - `-` `{type:"notebook";file:{filePath:string;cells:unknown[];};}`
    - `-` `{type:"text";file:{filePath:string;content:string;numLines:number;startLine:number;totalLines:number;truncatedByTokenCap?:boolean;};artifactRead?:{slug:string;…`
- `interface MonitorOutput`
    - `+` `endsWithFinalResponse?:true`
