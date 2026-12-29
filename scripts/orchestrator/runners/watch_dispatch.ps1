<#
.SYNOPSIS
    Unity Agent Workflow v4.7 -- Local Dispatch Watcher with Role-Scoped Builders, 0-Token Pre-QA Gate, DAG Validation & In-Project 6-Layer Isolated Blind QA Sandbox.

.DESCRIPTION
    Supports two dispatch contracts inside `<ProjectPath>\artifacts\dispatch\`:
      1. `pipeline.json` (multi-step specialist pipeline with per-step Pre-QA + Blind QA Gate & circuit breaker)
      2. `task.json` (single-task dispatch, with optional `"role"` and `"qa"` Blind QA Gate)

    Key guarantees:
      - Reads `scripts/orchestrator/config/roles.json` (100% gemini-4-neon; effort xhigh/high for Builders, medium for Blind QA).
      - Reads `scripts/tool-registry.json` and auto-injects ONLY the active role's verified reusable tools into Builder prompts.
      - Runs deterministic 0-token `scripts/orchestrator/qa_precheck.py` immediately after staging `qa-sandbox\` to fast-fail broken JSONs or fast-pass `--static-only` without spending LLM tokens.
      - Supports BOTH `taskFile` AND inline `taskPrompt` (100% compatible with AGY UI `u3d_stage_qa_workflow.py`).
      - Persists every attempt under `<ProjectPath>\artifacts\dispatch\runs\<stepId>\attempt-XX\`:
          - `builder-result.json`, `builder.stderr.log`
          - `qa-report.json`, `qa.stderr.log`
          - `qa-sandbox\` (persisted by default so every QA step is auditable; pass `-CleanQaSandbox` to delete after grading)
      - Enforces 6-layer Blind QA Isolation inside `qa-sandbox\`:
          1. CWD pinned to `qa-sandbox\` with `--mode plan --sandbox` and ZERO `--add-dir`
          2. Read-only `qa-settings.json` (`allow: []`), NEVER `--dangerously-skip-permissions`
          3. Boundary Stopper (`AGENTS.md` + `.qa-sandbox-boundary`) inside `qa-sandbox\` to halt upward config discovery
          4. Strict Whitelist staging (images only in `ref\`; images + approved quantitative audit JSON/MD in `evidence\`)
          5. Zero Builder logs/summaries leaked into Blind QA prompt (supports `qa.staticOnlyNote`)
          6. All staged files inside `qa-sandbox\` marked Read-Only before invoking Blind QA
      - Enforces `maxQaRetries` circuit breaker (default 2): stops with `status: "needs_human"` so the
        Orchestrator escalates via `ask_question` instead of looping endlessly.
#>
[CmdletBinding()]
param(
    [string]$ProjectPath = "",
    [string]$PipelinePath = "",
    [int]$PollIntervalSeconds = 2,
    [switch]$AllowAllTools,
    [switch]$CleanQaSandbox,
    [switch]$Once
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$RunnerDir = $PSScriptRoot
$OrchestratorRoot = (Resolve-Path (Join-Path $RunnerDir "..")).Path
$KitRoot = (Resolve-Path (Join-Path $OrchestratorRoot "..\..")).Path
if ([string]::IsNullOrWhiteSpace($ProjectPath)) {
    $ProjectPath = $KitRoot
} else {
    $ProjectPath = (Resolve-Path $ProjectPath).Path
}

$DispatchDir = Join-Path $ProjectPath "artifacts\dispatch"
$RunsRoot = Join-Path $DispatchDir "runs"
$QuotaDir = Join-Path $DispatchDir "quota"
$TaskJsonPath = Join-Path $DispatchDir "task.json"
$PipelineJsonPath = if ([string]::IsNullOrWhiteSpace($PipelinePath)) { Join-Path $DispatchDir "pipeline.json" } elseif ([System.IO.Path]::IsPathRooted($PipelinePath)) { $PipelinePath } else { Join-Path $ProjectPath $PipelinePath }
$QuotaBeforeJsonPath = Join-Path $QuotaDir "quota-before.json"
$QuotaAfterJsonPath = Join-Path $QuotaDir "quota-after.json"

$SchemaPath = Join-Path $OrchestratorRoot "schemas\result-schema.json"
$QaSchemaPath = Join-Path $OrchestratorRoot "schemas\qa-report-schema.json"
$SessionSettingsPath = Join-Path $OrchestratorRoot "config\builder-settings.json"
$QaSessionSettingsPath = Join-Path $OrchestratorRoot "config\qa-settings.json"
$RolesConfigPath = Join-Path $OrchestratorRoot "config\roles.json"
$ToolRegistryPath = Join-Path $KitRoot "scripts\tool-registry.json"
$QaPrecheckPath = Join-Path $OrchestratorRoot "qa_precheck.py"
$DagSchedulerPath = Join-Path $OrchestratorRoot "dag_scheduler.py"

foreach ($dir in @($DispatchDir, $RunsRoot, $QuotaDir)) {
    if (-not (Test-Path -LiteralPath $dir)) {
        New-Item -ItemType Directory -Path $dir -Force | Out-Null
    }
}
if (-not (Test-Path -LiteralPath $SchemaPath)) {
    Write-Error "Missing result schema at: $SchemaPath"
    exit 1
}

function Resolve-AgyExecutable {
    $cmd = Get-Command agy -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    if (-not [string]::IsNullOrWhiteSpace($env:AGY_BIN) -and (Test-Path -LiteralPath $env:AGY_BIN)) {
        return (Resolve-Path -LiteralPath $env:AGY_BIN).Path
    }
    $localFallback = Join-Path $env:LOCALAPPDATA "agy\bin\agy.exe"
    if (Test-Path -LiteralPath $localFallback) { return $localFallback }
    return ""
}

$AgyExe = Resolve-AgyExecutable
if ([string]::IsNullOrWhiteSpace($AgyExe)) {
    Write-Error "Command 'agy' not found on PATH or at '$env:LOCALAPPDATA\agy\bin\agy.exe'. Install Antigravity CLI or set AGY_BIN."
    exit 1
}

function Resolve-BlenderExecutable {
    $cmd = Get-Command blender -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    if (-not [string]::IsNullOrWhiteSpace($env:BLENDER_BIN) -and (Test-Path -LiteralPath $env:BLENDER_BIN)) {
        return (Resolve-Path -LiteralPath $env:BLENDER_BIN).Path
    }
    $found = @(Get-ChildItem -Path "C:\Program Files\Blender Foundation\Blender *\blender.exe" -File -ErrorAction SilentlyContinue | Sort-Object FullName -Descending)
    if ($found.Count -gt 0) { return $found[0].FullName }
    return ""
}

$BlenderExe = Resolve-BlenderExecutable
if (-not [string]::IsNullOrWhiteSpace($BlenderExe)) {
    $env:BLENDER_BIN = $BlenderExe
    $blenderDir = Split-Path -Parent $BlenderExe
    if ($env:PATH -notlike "*$blenderDir*") {
        $env:PATH = "$blenderDir;$env:PATH"
    }
}

function Resolve-PythonExecutable {
    if (-not [string]::IsNullOrWhiteSpace($env:PYTHON_BIN) -and (Test-Path -LiteralPath $env:PYTHON_BIN)) {
        return (Resolve-Path -LiteralPath $env:PYTHON_BIN).Path
    }
    $primary = [System.Collections.Generic.List[string]]::new()
    $fallback = [System.Collections.Generic.List[string]]::new()
    foreach ($candidate in @("python", "python3", "py")) {
        foreach ($cmd in @(Get-Command $candidate -All -ErrorAction SilentlyContinue)) {
            $src = $cmd.Source
            if ([string]::IsNullOrWhiteSpace($src) -or -not (Test-Path -LiteralPath $src)) { continue }
            if ($src -like "*\WindowsApps\*") {
                if (-not $fallback.Contains($src)) { $fallback.Add($src) }
            } else {
                if (-not $primary.Contains($src)) { $primary.Add($src) }
            }
        }
    }
    $ordered = @($primary) + @($fallback)
    $prevEap = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        foreach ($src in $ordered) {
            try {
                $probe = & $src -B -c "import sys; print(sys.executable)" 2>$null
                if ($LASTEXITCODE -eq 0 -and $null -ne $probe) {
                    $resolved = (($probe | Select-Object -First 1) + "").Trim()
                    if (-not [string]::IsNullOrWhiteSpace($resolved) -and (Test-Path -LiteralPath $resolved)) {
                        return $resolved
                    }
                    return $src
                }
            } catch {}
        }
    } finally {
        $ErrorActionPreference = $prevEap
    }
    return ""
}

$PythonExe = Resolve-PythonExecutable

function Resolve-UnityExecutable {
    $cmd = Get-Command unity -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    return ""
}

$UnityExe = Resolve-UnityExecutable

function Invoke-UnityEditorPreflight {
    param([string]$ExecProjectPath)
    if ([string]::IsNullOrWhiteSpace($UnityExe)) {
        return [pscustomobject]@{ blocked = $false; note = "" }
    }
    $projVer = Join-Path $ExecProjectPath "ProjectSettings\ProjectVersion.txt"
    if (-not (Test-Path -LiteralPath $projVer)) {
        return [pscustomobject]@{ blocked = $false; note = "" }
    }
    $prevEap = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        $statusRaw = & $UnityExe command editor status --project-path $ExecProjectPath --format json 2>$null
        if ($LASTEXITCODE -eq 0 -and $null -ne $statusRaw) {
            $statusText = ($statusRaw -join "`n")
            if ($statusText -match '"blocked_by_dialog"') {
                $msg = "Unity Editor at '$ExecProjectPath' is blocked by a modal dialog. Dismiss the dialog in Unity before retrying."
                try {
                    $parsed = $statusText | ConvertFrom-Json
                    $d = if ($parsed.PSObject.Properties["dialog"] -and $null -ne $parsed.dialog) {
                        $parsed.dialog
                    } elseif ($parsed.PSObject.Properties["data"] -and $parsed.data.PSObject.Properties["dialog"]) {
                        $parsed.data.dialog
                    } else { $null }
                    if ($null -ne $d) {
                        $msg = "Unity Editor blocked by modal dialog ('$($d.title)'): $($d.message). Dismiss in Unity Editor before retrying."
                    }
                } catch {}
                return [pscustomobject]@{ blocked = $true; note = $msg }
            }
            # Keep background/minimized Windows Unity Editor responsive during automated compiles & script runs
            $null = & $UnityExe command editor set_auto_tick --project-path $ExecProjectPath --enabled true 2>$null
            return [pscustomobject]@{ blocked = $false; note = "auto_tick=true" }
        }
    } catch {
    } finally {
        $ErrorActionPreference = $prevEap
    }
    return [pscustomobject]@{ blocked = $false; note = "" }
}

$AllowedModes = @("accept-edits", "auto", "plan")
$AllowedEfforts = @("none", "low", "medium", "high", "xhigh", "max")
$AllowedImageExts = @(".png", ".jpg", ".jpeg", ".webp")
$AllowedAuditNames = @(
    "lod-stats.json",
    "shader-audit.json",
    "grass-report.json",
    "budget.json",
    "playmode-snapshot.json",
    "ai-asset-report.md",
    "asset-library-summary.json",
    "calibration.json",
    "camera-calibration.json",
    "placement-catalog.json",
    "geo.json"
)
$AllowedAuditSuffixes = @("-stats.json", "-audit.json", "-report.json", "-snapshot.json", "-metrics.json", "-calibration.json", "-budget.json")

function Test-ModelHasPinnedEffort {
    param([string]$ModelName)
    if ([string]::IsNullOrWhiteSpace($ModelName)) { return $false }
    return ($ModelName -match '-(none|low|medium|high|xhigh|max)$')
}

function Save-JsonAtomic {
    param(
        [Parameter(Mandatory = $true)][string]$Path,
        [Parameter(Mandatory = $true)][object]$Object
    )
    $parent = Split-Path -Parent $Path
    if ($parent -and -not (Test-Path -LiteralPath $parent)) {
        New-Item -ItemType Directory -Path $parent -Force | Out-Null
    }
    $tmp = "$Path.tmp"
    $json = $Object | ConvertTo-Json -Depth 12
    [System.IO.File]::WriteAllText($tmp, $json + "`n", [System.Text.UTF8Encoding]::new($false))
    Move-Item -Path $tmp -Destination $Path -Force
}

function Get-SafeId {
    param([string]$Raw)
    if ([string]::IsNullOrWhiteSpace($Raw)) { return "step" }
    return ($Raw -replace '[^A-Za-z0-9_-]', '_')
}

function New-AttemptDir {
    param(
        [string]$RunsRootDir,
        [string]$StepId
    )
    $safeStep = Get-SafeId -Raw $StepId
    $stepDir = Join-Path $RunsRootDir $safeStep
    if (-not (Test-Path -LiteralPath $stepDir)) {
        New-Item -ItemType Directory -Path $stepDir -Force | Out-Null
    }
    $maxNum = 0
    foreach ($d in @(Get-ChildItem -LiteralPath $stepDir -Directory -ErrorAction SilentlyContinue)) {
        if ($d.Name -match '^attempt-(\d+)$') {
            $n = [int]$Matches[1]
            if ($n -gt $maxNum) { $maxNum = $n }
        }
    }
    $nextNum = $maxNum + 1
    $attemptName = "attempt-{0:D2}" -f $nextNum
    $attemptPath = Join-Path $stepDir $attemptName
    New-Item -ItemType Directory -Path $attemptPath -Force | Out-Null
    return [pscustomobject]@{
        number = $nextNum
        name = $attemptName
        path = $attemptPath
        relPath = "artifacts/dispatch/runs/$safeStep/$attemptName"
    }
}

function Capture-QuotaSnapshot {
    param([Parameter(Mandatory = $true)][string]$OutPath)
    try {
        $prevEnc = [Console]::OutputEncoding
        $prevEap = $ErrorActionPreference
        [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
        $ErrorActionPreference = "Continue"
        try {
            $lines = & $AgyExe usage --json 2>$null
            if ($LASTEXITCODE -eq 0 -and $null -ne $lines) {
                [System.IO.File]::WriteAllText($OutPath, (($lines -join "`n") + "`n"), [System.Text.UTF8Encoding]::new($false))
            }
        } finally {
            $ErrorActionPreference = $prevEap
            [Console]::OutputEncoding = $prevEnc
        }
    } catch {}
}

function Get-RolesConfig {
    if (Test-Path -LiteralPath $RolesConfigPath) {
        try {
            return ([System.IO.File]::ReadAllText($RolesConfigPath, [System.Text.Encoding]::UTF8) | ConvertFrom-Json)
        } catch {}
    }
    return $null
}

function Get-RoleVerifiedToolsBlock {
    param([string]$RoleName)
    if ([string]::IsNullOrWhiteSpace($RoleName) -or -not (Test-Path -LiteralPath $ToolRegistryPath)) { return "" }
    try {
        $reg = [System.IO.File]::ReadAllText($ToolRegistryPath, [System.Text.Encoding]::UTF8) | ConvertFrom-Json
        if ($null -eq $reg -or -not $reg.PSObject.Properties["tools"]) { return "" }
        $lines = [System.Collections.Generic.List[string]]::new()
        foreach ($t in $reg.tools) {
            if ($null -ne $t.roles -and ($t.roles -contains $RoleName)) {
                $outs = if ($null -ne $t.outputs) { ($t.outputs -join ",") } else { "" }
                $lines.Add("- $($t.id): $($t.path) [entry: $($t.entry)] (args: $($t.argsSummary); out: $outs)")
            }
        }
        if ($lines.Count -eq 0) { return "" }
        return "`nVerified Reusable Tools for role '$RoleName' (Call these verified tools via JSON/CLI; do NOT rewrite equivalent boilerplate scripts. Consolidate multi-view QA renders into 2x1/2x2/3x2 contact sheets via build_contact_sheet.py or CaptureMultiViewPanelJson before staging):`n" + ($lines -join "`n") + "`n"
    } catch {
        return ""
    }
}

function Get-RoleMeta {
    param([object]$RolesCfg, [string]$RoleName)
    if ($null -eq $RolesCfg -or [string]::IsNullOrWhiteSpace($RoleName)) { return $null }
    if ($RolesCfg.PSObject.Properties["roles"] -and $RolesCfg.roles.PSObject.Properties[$RoleName]) {
        return $RolesCfg.roles.$RoleName
    }
    return $null
}

function Get-QaCriticMeta {
    param([object]$RolesCfg, [string]$QaRole)
    if ($null -eq $RolesCfg -or [string]::IsNullOrWhiteSpace($QaRole)) { return $null }
    if ($RolesCfg.PSObject.Properties["qaCritics"] -and $RolesCfg.qaCritics.PSObject.Properties[$QaRole]) {
        return $RolesCfg.qaCritics.$QaRole
    }
    return $null
}

function Resolve-TargetProjectPath {
    param([object]$Obj, [string]$DefaultPath)
    if ($Obj.PSObject.Properties["projectPath"] -and -not [string]::IsNullOrWhiteSpace([string]$Obj.projectPath)) {
        $req = [string]$Obj.projectPath
        if (-not (Test-Path -LiteralPath $req)) {
            throw "Target projectPath not found: $req"
        }
        return (Resolve-Path -LiteralPath $req).Path
    }
    return $DefaultPath
}

function Invoke-AgyBuilder {
    param(
        [string]$StepId,
        [string]$ExecProjectPath,
        [string]$TaskFileRel,
        [string]$TaskPrompt,
        [string]$AttemptPath,
        [string]$Mode,
        [string]$Effort,
        [string]$Model,
        [string]$Timeout,
        [object]$ExtraAddDirs,
        [string]$OutResultPath,
        [string]$OutStderrPath,
        [string]$RoleName = "",
        [object]$RoleMeta = $null,
        [string]$QaFeedbackFile = ""
    )

    if ([string]::IsNullOrWhiteSpace($Mode) -and $null -ne $RoleMeta -and $RoleMeta.PSObject.Properties["mode"]) {
        $Mode = [string]$RoleMeta.mode
    }
    if ([string]::IsNullOrWhiteSpace($Effort) -and $null -ne $RoleMeta -and $RoleMeta.PSObject.Properties["effort"]) {
        $Effort = [string]$RoleMeta.effort
    }
    if ([string]::IsNullOrWhiteSpace($Model) -and $null -ne $RoleMeta -and $RoleMeta.PSObject.Properties["model"]) {
        $Model = [string]$RoleMeta.model
    }
    if ([string]::IsNullOrWhiteSpace($Model)) { $Model = "gemini-4-neon" }
    if ($AllowedModes -notcontains $Mode) { $Mode = "accept-edits" }
    if ($AllowedEfforts -notcontains $Effort) { $Effort = "xhigh" }

    # Support BOTH taskFile AND inline taskPrompt (100% parity with AGY UI)
    $taskFileForPrompt = ""
    if (-not [string]::IsNullOrWhiteSpace($TaskFileRel)) {
        $taskFileAbs = if ([System.IO.Path]::IsPathRooted($TaskFileRel)) { $TaskFileRel } else { Join-Path $ProjectPath $TaskFileRel }
        if (-not (Test-Path -LiteralPath $taskFileAbs) -and $ExecProjectPath -ine $ProjectPath) {
            $altAbs = Join-Path $ExecProjectPath $TaskFileRel
            if (Test-Path -LiteralPath $altAbs) { $taskFileAbs = $altAbs }
        }
        if (-not (Test-Path -LiteralPath $taskFileAbs)) {
            return [pscustomobject]@{ status = "failed"; exitCode = 1; deniedCount = 0; durationSeconds = 0; modelUsed = $Model; effortUsed = $Effort; qaArtifacts = @(); error = "Task markdown file not found: $taskFileAbs" }
        }
        $taskFileForPrompt = if ($ExecProjectPath.TrimEnd('\') -ieq $ProjectPath.TrimEnd('\')) { $TaskFileRel } else { $taskFileAbs }
    } elseif (-not [string]::IsNullOrWhiteSpace($TaskPrompt)) {
        $inlineTaskPath = Join-Path $AttemptPath "task-prompt.md"
        [System.IO.File]::WriteAllText($inlineTaskPath, $TaskPrompt + "`n", [System.Text.UTF8Encoding]::new($false))
        $taskFileForPrompt = $inlineTaskPath
    } else {
        return [pscustomobject]@{ status = "failed"; exitCode = 1; deniedCount = 0; durationSeconds = 0; modelUsed = $Model; effortUsed = $Effort; qaArtifacts = @(); error = "Step '$StepId' requires either 'taskFile' or 'taskPrompt'." }
    }

    $unityPreflight = Invoke-UnityEditorPreflight -ExecProjectPath $ExecProjectPath
    if ($unityPreflight.blocked) {
        Write-Warning "[Builder:$StepId] $($unityPreflight.note)"
        return [pscustomobject]@{ status = "blocked"; exitCode = 2; deniedCount = 0; durationSeconds = 0; modelUsed = $Model; effortUsed = $Effort; qaArtifacts = @(); error = $unityPreflight.note }
    }

    $roleContract = ""
    if (-not [string]::IsNullOrWhiteSpace($RoleName)) {
        $skillCsv = if ($null -ne $RoleMeta -and $RoleMeta.PSObject.Properties["skills"]) { ($RoleMeta.skills -join ", ") } else { "" }
        $unitySkillCsv = if ($null -ne $RoleMeta -and $RoleMeta.PSObject.Properties["unityPluginSkills"]) { ($RoleMeta.unityPluginSkills -join ", ") } else { "" }
        $lessonCsv = if ($null -ne $RoleMeta -and $RoleMeta.PSObject.Properties["lessons"]) { ($RoleMeta.lessons -join ", ") } else { "" }
        $roleContract = "[Role: $RoleName"
        if ($skillCsv) { $roleContract += " | Kit Skills: $skillCsv" }
        if ($unitySkillCsv) { $roleContract += " | Official Unity Plugin Skills (via using-unity/unity-pipeline): $unitySkillCsv" }
        if ($lessonCsv) { $roleContract += " | Lessons: $lessonCsv" }
        $roleContract += "] "
    }
    $toolsBlock = Get-RoleVerifiedToolsBlock -RoleName $RoleName
    $qaRetryBlock = ""
    if (-not [string]::IsNullOrWhiteSpace($QaFeedbackFile) -and (Test-Path -LiteralPath $QaFeedbackFile)) {
        $qaRetryBlock = " CRITICAL AUTO-RETRY QA FEEDBACK: The previous attempt FAILED Blind QA. Read '$QaFeedbackFile' FIRST and fix ALL listed blocker/major defects (and minor defects if quick) surgically while preserving everything that already passed, then re-run all required audits/captures."
    }
    $promptText = "${roleContract}Execute the dispatched task in '$taskFileForPrompt' (taskId: $StepId).${qaRetryBlock} Follow rules/AGENTS.md strictly (Blender-only for all 3D mesh generation, zero C# procedural meshes; use `$env:BLENDER_BIN` or `blender`), load ONLY the allowed kit skills, official Unity plugin skills, and lessons, run all required checks, and return ONLY a valid JSON object matching the provided schema.${toolsBlock}"

    $argsList = [System.Collections.Generic.List[string]]::new()
    $argsList.Add("-p"); $argsList.Add($promptText)
    $argsList.Add("--mode"); $argsList.Add($Mode)
    if (-not (Test-ModelHasPinnedEffort -ModelName $Model)) {
        $argsList.Add("--effort"); $argsList.Add($Effort)
    }
    $argsList.Add("--output-format"); $argsList.Add("json")
    $argsList.Add("--json-schema"); $argsList.Add($SchemaPath)

    if ($ExecProjectPath.TrimEnd('\') -ine $KitRoot.TrimEnd('\')) {
        $argsList.Add("--add-dir"); $argsList.Add($KitRoot)
    }
    if ($ProjectPath.TrimEnd('\') -ine $ExecProjectPath.TrimEnd('\') -and $ProjectPath.TrimEnd('\') -ine $KitRoot.TrimEnd('\')) {
        $argsList.Add("--add-dir"); $argsList.Add($ProjectPath)
    }
    if ($null -ne $ExtraAddDirs) {
        foreach ($d in $ExtraAddDirs) {
            if (-not [string]::IsNullOrWhiteSpace([string]$d) -and (Test-Path -LiteralPath ([string]$d))) {
                $argsList.Add("--add-dir"); $argsList.Add((Resolve-Path -LiteralPath ([string]$d)).Path)
            }
        }
    }
    $argsList.Add("--model"); $argsList.Add($Model)
    if (-not [string]::IsNullOrWhiteSpace($Timeout) -and $Timeout -ne "0s") {
        $argsList.Add("--print-timeout"); $argsList.Add($Timeout)
    }
    if ($AllowAllTools) {
        $argsList.Add("--dangerously-skip-permissions")
    } elseif (Test-Path -LiteralPath $SessionSettingsPath) {
        $argsList.Add("--settings"); $argsList.Add($SessionSettingsPath)
    }

    $sw = [System.Diagnostics.Stopwatch]::StartNew()
    $exitCode = 1
    Push-Location $ExecProjectPath
    try {
        Write-Host "[$(Get-Date -Format 'HH:mm:ss')] [Builder:$StepId] role=$($RoleName -replace '^$','none') model=$Model mode=$Mode effort=$Effort" -ForegroundColor DarkGray
        $prevOutEnc = [Console]::OutputEncoding
        $prevEap = $ErrorActionPreference
        [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
        $ErrorActionPreference = "Continue"
        try {
            $argArray = $argsList.ToArray()
            $stdoutLines = & $AgyExe @argArray 2> $OutStderrPath
            $exitCode = $LASTEXITCODE
            $stdoutText = if ($null -ne $stdoutLines) { ($stdoutLines -join "`n") + "`n" } else { "" }
            [System.IO.File]::WriteAllText($OutResultPath, $stdoutText, [System.Text.UTF8Encoding]::new($false))
        } finally {
            $ErrorActionPreference = $prevEap
            [Console]::OutputEncoding = $prevOutEnc
        }
    } catch {
        $exitCode = 1
        [System.IO.File]::WriteAllText($OutStderrPath, $_.Exception.ToString(), [System.Text.UTF8Encoding]::new($false))
    } finally {
        Pop-Location
        $sw.Stop()
    }

    $finalStatus = if ($exitCode -eq 0) { "done" } else { "failed" }
    $deniedCount = 0
    $errMsg = ""
    $qaArtifacts = @()
    if ($exitCode -eq 0 -and (Test-Path -LiteralPath $OutResultPath)) {
        try {
            $resObj = [System.IO.File]::ReadAllText($OutResultPath, [System.Text.Encoding]::UTF8) | ConvertFrom-Json
            if ($resObj.PSObject.Properties["denied_actions"] -and $null -ne $resObj.denied_actions -and $resObj.denied_actions.Count -gt 0) {
                $deniedCount = $resObj.denied_actions.Count
                $finalStatus = "blocked"
                $exitCode = 2
                $errMsg = "Builder had $deniedCount denied action(s)."
            }
            $payload = if ($resObj.PSObject.Properties["structured_output"] -and $null -ne $resObj.structured_output) { $resObj.structured_output } else { $resObj }
            if ($payload.PSObject.Properties["qaArtifacts"] -and $null -ne $payload.qaArtifacts) {
                $qaArtifacts = @($payload.qaArtifacts)
            }
            if ($finalStatus -eq "done" -and $payload.PSObject.Properties["status"]) {
                $bStatus = ([string]$payload.status).ToLowerInvariant()
                if ($bStatus -eq "blocked") {
                    $finalStatus = "blocked"
                    $exitCode = 2
                    if ($payload.PSObject.Properties["blockers"] -and $payload.blockers.Count -gt 0) {
                        $errMsg = ($payload.blockers -join "; ")
                    }
                } elseif ($bStatus -eq "failed" -or $bStatus -eq "partial") {
                    $finalStatus = $bStatus
                    $exitCode = 1
                    if ($payload.PSObject.Properties["summary"]) { $errMsg = [string]$payload.summary }
                }
            }
        } catch {}
    }

    return [pscustomobject]@{
        status = $finalStatus
        exitCode = $exitCode
        deniedCount = $deniedCount
        durationSeconds = [math]::Round($sw.Elapsed.TotalSeconds, 2)
        modelUsed = $Model
        effortUsed = $Effort
        qaArtifacts = $qaArtifacts
        error = $errMsg
    }
}

function Test-WhitelistedSandboxFile {
    param(
        [System.IO.FileInfo]$File,
        [bool]$AllowAuditDocs
    )
    $name = $File.Name
    $lowName = $name.ToLowerInvariant()
    $ext = $File.Extension.ToLowerInvariant()
    if ($AllowedImageExts -contains $ext) { return $true }
    if (-not $AllowAuditDocs) { return $false }
    if ($lowName -eq "ai-asset-report.md") { return $true }
    if ($name -match '^(AGENTS|SCENE_CONTEXT|PROJECT_CONTEXT|production-plan|task|task-prompt|result|builder-result|qa-report|pipeline|ai-asset-report|asset-library-catalog|ref-catalog)\.(md|json)$') {
        return $false
    }
    if ($AllowedAuditNames -contains $lowName) { return $true }
    foreach ($suf in $AllowedAuditSuffixes) {
        if ($lowName.EndsWith($suf)) { return $true }
    }
    return $false
}

function Copy-SandboxItems {
    param(
        [string]$BaseDir,
        [object]$PathsOrGlobs,
        [string]$DestDir,
        [bool]$AllowAuditDocs
    )
    if ($null -eq $PathsOrGlobs) { return 0 }
    if (-not (Test-Path -LiteralPath $DestDir)) {
        New-Item -ItemType Directory -Path $DestDir -Force | Out-Null
    }
    $count = 0
    $seenNames = [System.Collections.Generic.HashSet[string]]::new([System.StringComparer]::OrdinalIgnoreCase)
    foreach ($item in $PathsOrGlobs) {
        $rawPath = [string]$item
        if ([string]::IsNullOrWhiteSpace($rawPath)) { continue }
        $fullPattern = if ([System.IO.Path]::IsPathRooted($rawPath)) { $rawPath } else { Join-Path $BaseDir $rawPath }
        $matched = @(Get-ChildItem -Path $fullPattern -File -ErrorAction SilentlyContinue)
        foreach ($f in $matched) {
            if (-not (Test-WhitelistedSandboxFile -File $f -AllowAuditDocs $AllowAuditDocs)) { continue }
            $targetName = $f.Name
            if (-not $seenNames.Add($targetName)) {
                $parentTag = if ($f.Directory) { ($f.Directory.Name -replace '[^A-Za-z0-9_-]', '_') } else { "dup" }
                $targetName = "${parentTag}__$($f.Name)"
                if (-not $seenNames.Add($targetName)) {
                    $targetName = ("{0:D2}__{1}" -f ($count + 1), $f.Name)
                    [void]$seenNames.Add($targetName)
                }
            }
            $destPath = Join-Path $DestDir $targetName
            Copy-Item -LiteralPath $f.FullName -Destination $destPath -Force
            $count++
        }
    }
    return $count
}

function Remove-SandboxForce {
    param([string]$SandboxDir)
    if (-not (Test-Path -LiteralPath $SandboxDir)) { return }
    foreach ($f in @(Get-ChildItem -LiteralPath $SandboxDir -Recurse -File -Force -ErrorAction SilentlyContinue)) {
        try { Set-ItemProperty -LiteralPath $f.FullName -Name IsReadOnly -Value $false -ErrorAction SilentlyContinue } catch {}
    }
    Remove-Item -LiteralPath $SandboxDir -Recurse -Force -ErrorAction SilentlyContinue
}

function Invoke-IsolatedBlindQa {
    param(
        [string]$StepId,
        [string]$ExecProjectPath,
        [object]$QaSpec,
        [string]$FallbackQaRole,
        [string]$PipelineQaModel,
        [string]$DefaultModel,
        [object]$RolesCfg,
        [object]$AttemptInfo,
        [object]$BuilderArtifacts = @()
    )

    if (-not (Test-Path -LiteralPath $QaSchemaPath)) {
        return [pscustomobject]@{ verdict = "FAIL"; exitCode = 1; reportPath = ""; sandboxRelPath = ""; durationSeconds = 0; modelUsed = ""; summary = "Missing qa-report-schema.json at $QaSchemaPath" }
    }

    $qaRole = if ($QaSpec.PSObject.Properties["qaRole"] -and $QaSpec.qaRole) {
        [string]$QaSpec.qaRole
    } elseif (-not [string]::IsNullOrWhiteSpace($FallbackQaRole)) {
        $FallbackQaRole
    } else {
        "qa-level"
    }

    $criticMeta = Get-QaCriticMeta -RolesCfg $RolesCfg -QaRole $qaRole
    $qaEffort = if ($QaSpec.PSObject.Properties["effort"] -and $QaSpec.effort) {
        [string]$QaSpec.effort
    } elseif ($null -ne $criticMeta -and $criticMeta.PSObject.Properties["effort"] -and $criticMeta.effort) {
        [string]$criticMeta.effort
    } else {
        "medium"
    }
    $qaModel = if ($QaSpec.PSObject.Properties["model"] -and $QaSpec.model) {
        [string]$QaSpec.model
    } elseif ($null -ne $criticMeta -and $criticMeta.PSObject.Properties["model"] -and $criticMeta.model) {
        [string]$criticMeta.model
    } elseif (-not [string]::IsNullOrWhiteSpace($PipelineQaModel)) {
        $PipelineQaModel
    } else {
        $DefaultModel
    }
    if ([string]::IsNullOrWhiteSpace($qaModel)) { $qaModel = "gemini-4-neon" }

    $skillRel = "scripts/orchestrator/qa-skills/$qaRole.md"
    $stageName = "level-assembly"
    if ($null -ne $criticMeta) {
        if ($criticMeta.PSObject.Properties["skillFile"]) { $skillRel = [string]$criticMeta.skillFile }
        if ($criticMeta.PSObject.Properties["stage"]) { $stageName = [string]$criticMeta.stage }
    }
    $skillAbs = Join-Path $KitRoot $skillRel
    if (-not (Test-Path -LiteralPath $skillAbs)) {
        return [pscustomobject]@{ verdict = "FAIL"; exitCode = 1; reportPath = ""; sandboxRelPath = ""; durationSeconds = 0; modelUsed = $qaModel; summary = "Missing QA skill file: $skillAbs" }
    }

    # In-project persistent QA Sandbox inside artifacts/dispatch/runs/<stepId>/attempt-XX/qa-sandbox/
    $sandboxDir = Join-Path $AttemptInfo.path "qa-sandbox"
    $sandboxRel = "$($AttemptInfo.relPath)/qa-sandbox"
    if (Test-Path -LiteralPath $sandboxDir) {
        Remove-SandboxForce -SandboxDir $sandboxDir
    }
    $refDir = Join-Path $sandboxDir "ref"
    $evidenceDir = Join-Path $sandboxDir "evidence"
    New-Item -ItemType Directory -Path $refDir -Force | Out-Null
    New-Item -ItemType Directory -Path $evidenceDir -Force | Out-Null

    $qaReportPath = Join-Path $AttemptInfo.path "qa-report.json"
    $qaStderrPath = Join-Path $AttemptInfo.path "qa.stderr.log"

    $sw = [System.Diagnostics.Stopwatch]::StartNew()
    $exitCode = 1
    $qaRawOut = ""
    try {
        # Layer 3: Boundary Stopper (halts upward config/rule discovery inside repo)
        [System.IO.File]::WriteAllText((Join-Path $sandboxDir ".qa-sandbox-boundary"), "BLIND_QA_ISOLATED_SANDBOX`n", [System.Text.UTF8Encoding]::new($false))
        $boundaryAgents = @(
            "# Blind QA Sandbox Boundary",
            "You are an isolated Blind QA Critic. Read ONLY 'qa-skill.md', 'ref/*', and 'evidence/*' inside this folder.",
            "Do NOT inspect parent directories, source code, git history, docs, or builder logs."
        ) -join "`n"
        [System.IO.File]::WriteAllText((Join-Path $sandboxDir "AGENTS.md"), $boundaryAgents + "`n", [System.Text.UTF8Encoding]::new($false))
        Copy-Item -LiteralPath $skillAbs -Destination (Join-Path $sandboxDir "qa-skill.md") -Force

        # Layer 4: Strict Whitelist staging (merge declared evidenceFiles + Builder qaArtifacts)
        $refList = if ($QaSpec.PSObject.Properties["refFiles"]) { $QaSpec.refFiles } elseif ($QaSpec.PSObject.Properties["refPaths"]) { $QaSpec.refPaths } else { @() }
        $evList = [System.Collections.Generic.List[string]]::new()
        if ($QaSpec.PSObject.Properties["evidenceFiles"] -and $null -ne $QaSpec.evidenceFiles) {
            foreach ($e in $QaSpec.evidenceFiles) { $evList.Add([string]$e) }
        } elseif ($QaSpec.PSObject.Properties["evidencePaths"] -and $null -ne $QaSpec.evidencePaths) {
            foreach ($e in $QaSpec.evidencePaths) { $evList.Add([string]$e) }
        }
        if ($null -ne $BuilderArtifacts) {
            foreach ($a in $BuilderArtifacts) {
                $as = [string]$a
                if (-not [string]::IsNullOrWhiteSpace($as) -and -not $evList.Contains($as)) { $evList.Add($as) }
            }
        }

        $refCount = Copy-SandboxItems -BaseDir $ExecProjectPath -PathsOrGlobs $refList -DestDir $refDir -AllowAuditDocs $false
        $evCount = Copy-SandboxItems -BaseDir $ExecProjectPath -PathsOrGlobs $evList -DestDir $evidenceDir -AllowAuditDocs $true

        # Layer 6: Lock all files in qa-sandbox Read-Only before invoking Blind QA
        foreach ($f in @(Get-ChildItem -LiteralPath $sandboxDir -Recurse -File -Force -ErrorAction SilentlyContinue)) {
            try { Set-ItemProperty -LiteralPath $f.FullName -Name IsReadOnly -Value $true -ErrorAction SilentlyContinue } catch {}
        }

        if ($evCount -eq 0) {
            $missingReport = [ordered]@{
                stepId = $StepId
                stage = $stageName
                qaSkill = $qaRole
                verdict = "FAIL"
                summary = "No whitelisted evidence files found to stage into Blind QA Sandbox."
                evidenceReviewed = @()
                defects = @(
                    [ordered]@{
                        id = "QA-MISSING-EVIDENCE"
                        severity = "blocker"
                        evidenceImage = "none"
                        region = "qa-sandbox/evidence"
                        observed = "0 whitelisted evidence files matched qa.evidenceFiles / qaArtifacts."
                        expected = "All required renders and quantitative audit JSONs present."
                        fixHint = "Ensure Builder writes required QA PNGs and allowed audit JSONs to the declared evidence paths."
                    }
                )
            }
            Save-JsonAtomic -Path $qaReportPath -Object $missingReport
            return [pscustomobject]@{ verdict = "FAIL"; exitCode = 0; reportPath = $qaReportPath; sandboxRelPath = $sandboxRel; durationSeconds = 0; modelUsed = $qaModel; summary = $missingReport.summary }
        }

        $staticOnly = ($QaSpec.PSObject.Properties["staticOnlyNote"] -and [bool]$QaSpec.staticOnlyNote)

        # Deterministic 0-Token Pre-QA Gate (exit 0 = static PASS, exit 2 = deterministic FAIL, exit 10 = proceed to AI)
        if (-not [string]::IsNullOrWhiteSpace($PythonExe) -and (Test-Path -LiteralPath $QaPrecheckPath)) {
            $preArgs = [System.Collections.Generic.List[string]]::new()
            $preArgs.Add("-B"); $preArgs.Add($QaPrecheckPath)
            $preArgs.Add("--stage"); $preArgs.Add($stageName)
            $preArgs.Add("--step-id"); $preArgs.Add($StepId)
            $preArgs.Add("--qa-role"); $preArgs.Add($qaRole)
            $preArgs.Add("--sandbox-dir"); $preArgs.Add($sandboxDir)
            $preArgs.Add("--out-report"); $preArgs.Add($qaReportPath)
            if ($staticOnly) { $preArgs.Add("--static-only") }

            $prevPreEap = $ErrorActionPreference
            $ErrorActionPreference = "Continue"
            $preExit = 10
            try {
                $preArgArr = $preArgs.ToArray()
                $null = & $PythonExe @preArgArr 2>> $qaStderrPath
                $preExit = $LASTEXITCODE
            } finally {
                $ErrorActionPreference = $prevPreEap
            }

            if ($preExit -eq 0 -or $preExit -eq 2) {
                $preVerdict = if ($preExit -eq 0) { "PASS" } else { "FAIL" }
                $preSummary = if ($preExit -eq 0) { "Deterministic 0-token Pre-QA Gate PASSED (static-only)." } else { "Deterministic 0-token Pre-QA Gate FAILED." }
                if (Test-Path -LiteralPath $qaReportPath) {
                    try {
                        $preDoc = [System.IO.File]::ReadAllText($qaReportPath, [System.Text.Encoding]::UTF8) | ConvertFrom-Json
                        if ($preDoc.PSObject.Properties["verdict"]) { $preVerdict = ([string]$preDoc.verdict).ToUpperInvariant() }
                        if ($preDoc.PSObject.Properties["summary"]) { $preSummary = [string]$preDoc.summary }
                    } catch {}
                }
                $preColor = if ($preVerdict -eq "PASS") { "Green" } else { "Red" }
                Write-Host "[$(Get-Date -Format 'HH:mm:ss')] [PreQA:$qaRole] $preVerdict (0 tokens, AI Blind QA skipped) -- $preSummary" -ForegroundColor $preColor
                return [pscustomobject]@{
                    verdict = $preVerdict
                    exitCode = 0
                    reportPath = $qaReportPath
                    sandboxRelPath = $sandboxRel
                    durationSeconds = [math]::Round($sw.Elapsed.TotalSeconds, 2)
                    modelUsed = "qa_precheck(0-token)"
                    summary = $preSummary
                }
            } elseif ($preExit -eq 10) {
                Write-Host "[$(Get-Date -Format 'HH:mm:ss')] [PreQA:$qaRole] PASS deterministic checks -> forwarding to Blind QA AI" -ForegroundColor DarkCyan
            } else {
                Write-Warning "[PreQA:$qaRole] Unexpected precheck exitCode=$preExit; continuing to Blind QA AI."
            }
        }

        $extraNote = if ($staticOnly) { " Note: Static-only check requested -- do NOT fail solely for omitted PNG renders." } else { "" }

        $stagedRefNames = @(Get-ChildItem -LiteralPath $refDir -File -ErrorAction SilentlyContinue | Sort-Object Name | ForEach-Object { "ref/" + $_.Name })
        $stagedEvNames = @(Get-ChildItem -LiteralPath $evidenceDir -File -ErrorAction SilentlyContinue | Sort-Object Name | ForEach-Object { "evidence/" + $_.Name })
        $refListJson = ConvertTo-Json -InputObject $stagedRefNames -Compress
        $evListJson = ConvertTo-Json -InputObject $stagedEvNames -Compress

        # Layer 5: Zero Builder summary/logs leaked into Blind QA prompt (100% parity with AGY UI)
        $qaPrompt = "You are running in a 6-layer isolated read-only Blind QA Sandbox for stepId '$StepId' (stage: '$stageName', qaSkill: '$qaRole'). Do NOT run any shell/Bash commands (shell execution is intentionally disabled in this read-only sandbox). Use ONLY your file-reading tool on these exact relative paths: 1) 'qa-skill.md', 2) Reference files ($refCount): $refListJson, 3) Evidence files ($evCount): $evListJson. Do NOT attempt to access any path outside this working directory. Judge strictly and objectively.${extraNote} Return ONLY valid JSON matching the provided schema."

        # Layer 1 & 2: CWD = qa-sandbox, --mode plan --sandbox, NO --add-dir, qa-settings.json (allow: [])
        $argsList = [System.Collections.Generic.List[string]]::new()
        $argsList.Add("-p"); $argsList.Add($qaPrompt)
        $argsList.Add("--mode"); $argsList.Add("plan")
        $argsList.Add("--sandbox")
        if (-not (Test-ModelHasPinnedEffort -ModelName $qaModel)) {
            $argsList.Add("--effort"); $argsList.Add($qaEffort)
        }
        $argsList.Add("--output-format"); $argsList.Add("json")
        $argsList.Add("--json-schema"); $argsList.Add($QaSchemaPath)
        if (Test-Path -LiteralPath $QaSessionSettingsPath) {
            $argsList.Add("--settings"); $argsList.Add($QaSessionSettingsPath)
        }
        $argsList.Add("--model"); $argsList.Add($qaModel)

        Push-Location $sandboxDir
        try {
            Write-Host "[$(Get-Date -Format 'HH:mm:ss')] [BlindQA:$qaRole] Staging $refCount ref + $evCount evidence -> $sandboxRel (model=$qaModel, effort=$qaEffort)" -ForegroundColor Magenta
            $prevOutEnc = [Console]::OutputEncoding
            $prevEap = $ErrorActionPreference
            [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
            $ErrorActionPreference = "Continue"
            try {
                $argArray = $argsList.ToArray()
                $stdoutLines = & $AgyExe @argArray 2> $qaStderrPath
                $exitCode = $LASTEXITCODE
                $qaRawOut = if ($null -ne $stdoutLines) { ($stdoutLines -join "`n") + "`n" } else { "" }
                [System.IO.File]::WriteAllText($qaReportPath, $qaRawOut, [System.Text.UTF8Encoding]::new($false))
            } finally {
                $ErrorActionPreference = $prevEap
                [Console]::OutputEncoding = $prevOutEnc
            }
        } catch {
            $exitCode = 1
            [System.IO.File]::WriteAllText($qaStderrPath, $_.Exception.ToString(), [System.Text.UTF8Encoding]::new($false))
        } finally {
            Pop-Location
        }
    } finally {
        $sw.Stop()
        if ($CleanQaSandbox -and (Test-Path -LiteralPath $sandboxDir)) {
            Remove-SandboxForce -SandboxDir $sandboxDir
        }
    }

    $verdict = "FAIL"
    $summary = "Blind QA execution failed (exitCode=$exitCode)."
    $defects = @()
    if ($exitCode -eq 0 -and -not [string]::IsNullOrWhiteSpace($qaRawOut)) {
        try {
            $parsed = $qaRawOut | ConvertFrom-Json
            $payload = if ($parsed.PSObject.Properties["structured_output"] -and $null -ne $parsed.structured_output) { $parsed.structured_output } else { $parsed }
            if ($payload.PSObject.Properties["verdict"]) {
                $verdict = ([string]$payload.verdict).ToUpperInvariant()
            }
            if ($payload.PSObject.Properties["summary"]) {
                $summary = [string]$payload.summary
            }
            if ($payload.PSObject.Properties["defects"] -and $null -ne $payload.defects) {
                $defects = @($payload.defects)
            }
        } catch {
            $verdict = "FAIL"
            $summary = "Failed to parse Blind QA JSON output."
        }
    }

    return [pscustomobject]@{
        verdict = $verdict
        exitCode = $exitCode
        reportPath = $qaReportPath
        sandboxRelPath = $sandboxRel
        durationSeconds = [math]::Round($sw.Elapsed.TotalSeconds, 2)
        modelUsed = $qaModel
        summary = $summary
        defects = $defects
    }
}

Write-Host "============================================================" -ForegroundColor DarkCyan
Write-Host " Unity Agent Workflow v4.7 - Orchestrator & Blind QA Watcher" -ForegroundColor Cyan
Write-Host " Kit Root     : $KitRoot"
Write-Host " Project Path : $ProjectPath"
Write-Host " agy CLI      : $AgyExe"
Write-Host " Python CLI   : $(if ($PythonExe) { $PythonExe } else { 'NOT FOUND (Pre-QA 0-token gate disabled)' })"
Write-Host " Blender CLI  : $(if ($BlenderExe) { $BlenderExe } else { 'NOT FOUND (install Blender 5.2+ or set BLENDER_BIN)' })"
Write-Host " QA Runs Root : $RunsRoot (persistent 6-layer isolated qa-sandbox)"
Write-Host " Watch Files  : pipeline.json | task.json"
Write-Host " Press Ctrl+C to stop. (Auto-reload enabled on script update)"
Write-Host "============================================================" -ForegroundColor DarkCyan

$ScriptSelfPath = $PSCommandPath
$ScriptSelfMtime = if ($ScriptSelfPath -and (Test-Path -LiteralPath $ScriptSelfPath)) {
    (Get-Item -LiteralPath $ScriptSelfPath).LastWriteTimeUtc
} else { $null }

while ($true) {
    if (-not $Once -and $null -ne $ScriptSelfMtime -and (Test-Path -LiteralPath $ScriptSelfPath)) {
        try {
            $currentMtime = (Get-Item -LiteralPath $ScriptSelfPath).LastWriteTimeUtc
            if ($currentMtime -ne $ScriptSelfMtime) {
                Write-Host "[$(Get-Date -Format 'HH:mm:ss')] [orchestrator] watch_dispatch.ps1 updated on disk -> exiting with code 42 for auto-reload..." -ForegroundColor Cyan
                exit 42
            }
        } catch {}
    }

    $didWork = $false

    # =========================================================================
    # MODE A: v4.3 Specialist Pipeline (`artifacts/dispatch/pipeline.json`)
    # =========================================================================
    if (Test-Path -LiteralPath $PipelineJsonPath) {
        $pipe = $null
        try {
            $rawP = [System.IO.File]::ReadAllText($PipelineJsonPath, [System.Text.Encoding]::UTF8)
            if (-not [string]::IsNullOrWhiteSpace($rawP)) { $pipe = $rawP | ConvertFrom-Json }
        } catch {
            Write-Warning "[orchestrator] Failed to parse pipeline.json: $($_.Exception.Message)"
        }

        if ($null -ne $pipe -and $pipe.PSObject.Properties["status"] -and $pipe.status -eq "queued") {
            $didWork = $true
            $rolesCfg = Get-RolesConfig
            $pipeId = if ($pipe.PSObject.Properties["pipelineId"]) { [string]$pipe.pipelineId } else { "pipe-$(Get-Date -Format 'yyyyMMdd-HHmmss')" }
            Write-Host "`n[$(Get-Date -Format 'HH:mm:ss')] Picked up v4.7 pipeline: $pipeId" -ForegroundColor Green

            # Recover any orphaned 'running' steps left behind by a previously stopped/interrupted run
            $recoveredStale = [System.Collections.Generic.List[string]]::new()
            foreach ($stCheck in @($pipe.steps)) {
                if ($stCheck.PSObject.Properties["status"] -and [string]$stCheck.status -eq "running") {
                    $stCheck | Add-Member -NotePropertyName "status" -NotePropertyValue "queued" -Force
                    $recoveredStale.Add([string]$stCheck.stepId)
                }
            }
            if ($recoveredStale.Count -gt 0) {
                Write-Host "[$(Get-Date -Format 'HH:mm:ss')] [orchestrator] Recovered stale 'running' step(s) -> queued: $($recoveredStale -join ', ')" -ForegroundColor Yellow
            }

            $pipe | Add-Member -NotePropertyName "status" -NotePropertyValue "running" -Force
            $pipe | Add-Member -NotePropertyName "runner" -NotePropertyValue "cli-watch_dispatch" -Force
            $pipe | Add-Member -NotePropertyName "startedAt" -NotePropertyValue (Get-Date -Format "o") -Force
            Save-JsonAtomic -Path $PipelineJsonPath -Object $pipe
            Capture-QuotaSnapshot -OutPath $QuotaBeforeJsonPath

            $pipeStatus = "done"
            $pipeExitCode = 0
            try {
                $execProjectPath = Resolve-TargetProjectPath -Obj $pipe -DefaultPath $ProjectPath
                $defaultModel = if ($pipe.PSObject.Properties["model"]) { [string]$pipe.model } else { "" }
                $pipelineQaModel = if ($pipe.PSObject.Properties["qaModel"]) { [string]$pipe.qaModel } else { "" }
                $defaultTimeout = if ($pipe.PSObject.Properties["timeout"]) { [string]$pipe.timeout } else { "0s" }
                $extraDirs = if ($pipe.PSObject.Properties["extraAddDirs"]) { $pipe.extraAddDirs } else { @() }
                $maxQaRetries = if ($pipe.PSObject.Properties["maxQaRetries"] -and $null -ne $pipe.maxQaRetries) {
                    [int]$pipe.maxQaRetries
                } elseif ($null -ne $rolesCfg -and $rolesCfg.PSObject.Properties["defaultMaxQaRetries"]) {
                    [int]$rolesCfg.defaultMaxQaRetries
                } else { 2 }
                $failPolicy = if ($pipe.PSObject.Properties["failPolicy"] -and $pipe.failPolicy) { [string]$pipe.failPolicy } else { "cancel-dependents" }

                # v4.5 Fail-Fast 0-Token DAG Validation (cycles & missing dependsOn)
                $effectiveDeps = @{}
                if ($PythonExe -and (Test-Path -LiteralPath $DagSchedulerPath)) {
                    $dagCheckRaw = & $PythonExe -B $DagSchedulerPath --validate $PipelineJsonPath 2>&1
                    if ($LASTEXITCODE -ne 0) {
                        throw "Invalid DAG in $PipelineJsonPath : $dagCheckRaw"
                    }
                    try {
                        $dagObj = ($dagCheckRaw -join "`n") | ConvertFrom-Json
                        if ($null -ne $dagObj -and $dagObj.PSObject.Properties["effectiveDeps"] -and $null -ne $dagObj.effectiveDeps) {
                            foreach ($prop in $dagObj.effectiveDeps.PSObject.Properties) {
                                $effectiveDeps[$prop.Name] = @($prop.Value)
                            }
                        }
                    } catch {}
                }

                $stepMap = @{}
                $anyExplicitDeps = $false
                foreach ($stItem in $pipe.steps) {
                    $stepMap[[string]$stItem.stepId] = $stItem
                    if ($stItem.PSObject.Properties["dependsOn"] -and $null -ne $stItem.dependsOn) { $anyExplicitDeps = $true }
                }
                if ($effectiveDeps.Count -eq 0) {
                    $prevStepId = ""
                    foreach ($stItem in $pipe.steps) {
                        $sidKey = [string]$stItem.stepId
                        if ($anyExplicitDeps) {
                            $effectiveDeps[$sidKey] = if ($stItem.PSObject.Properties["dependsOn"] -and $null -ne $stItem.dependsOn) { @($stItem.dependsOn | ForEach-Object { [string]$_ }) } else { @() }
                        } else {
                            $effectiveDeps[$sidKey] = if ($prevStepId) { @($prevStepId) } else { @() }
                        }
                        $prevStepId = $sidKey
                    }
                }

                # Topological DAG loop: pick next queued step whose dependencies are ALL done (order-independent)
                $terminalFailStates = @("failed", "qa_failed", "needs_human", "blocked", "partial", "blocked_by_dep")
                while ($true) {
                    $step = $null
                    $markedBlocked = $false
                    foreach ($cand in $pipe.steps) {
                        $curSt = if ($cand.PSObject.Properties["status"] -and $cand.status) { [string]$cand.status } else { "queued" }
                        if ($curSt -ne "queued") { continue }
                        $candId = [string]$cand.stepId
                        $depsForCand = if ($effectiveDeps.ContainsKey($candId)) { @($effectiveDeps[$candId]) } else { @() }
                        $failedDep = ""
                        $allDone = $true
                        foreach ($depId in $depsForCand) {
                            $depObj = $stepMap[[string]$depId]
                            $depSt = if ($null -ne $depObj -and $depObj.PSObject.Properties["status"] -and $depObj.status) { [string]$depObj.status } else { "queued" }
                            if ($depSt -in $terminalFailStates) {
                                $failedDep = [string]$depId
                                $allDone = $false
                                break
                            }
                            if ($depSt -ne "done") {
                                $allDone = $false
                            }
                        }
                        if ($failedDep) {
                            $cand | Add-Member -NotePropertyName "status" -NotePropertyValue "blocked_by_dep" -Force
                            $cand | Add-Member -NotePropertyName "blockedBy" -NotePropertyValue $failedDep -Force
                            Save-JsonAtomic -Path $PipelineJsonPath -Object $pipe
                            $markedBlocked = $true
                            continue
                        }
                        if ($allDone) {
                            $step = $cand
                            break
                        }
                    }
                    if ($null -eq $step) {
                        if ($markedBlocked) { continue }
                        break
                    }
                    $sId = [string]$step.stepId
                    $sRole = if ($step.PSObject.Properties["role"]) { [string]$step.role } else { "" }
                    $roleMeta = Get-RoleMeta -RolesCfg $rolesCfg -RoleName $sRole
                    $sTaskFile = if ($step.PSObject.Properties["taskFile"] -and $step.taskFile) { [string]$step.taskFile } else { "" }
                    $sTaskPrompt = if ($step.PSObject.Properties["taskPrompt"] -and $step.taskPrompt) { [string]$step.taskPrompt } else { "" }
                    $sMode = if ($step.PSObject.Properties["mode"] -and $step.mode) { [string]$step.mode } else { "" }
                    $sEffort = if ($step.PSObject.Properties["effort"] -and $step.effort) { [string]$step.effort } else { "" }
                    $sModel = if ($step.PSObject.Properties["model"] -and $step.model) {
                        [string]$step.model
                    } elseif ($null -ne $roleMeta -and $roleMeta.PSObject.Properties["model"] -and $roleMeta.model) {
                        [string]$roleMeta.model
                    } else {
                        $defaultModel
                    }
                    $pairedQa = if ($null -ne $roleMeta -and $roleMeta.PSObject.Properties["pairedQa"]) { [string]$roleMeta.pairedQa } else { "" }

                    $autoRetryOnQaFail = if ($pipe.PSObject.Properties["autoRetryOnQaFail"] -and $null -ne $pipe.autoRetryOnQaFail) { [bool]$pipe.autoRetryOnQaFail } else { $false }
                    $qaFeedbackPath = ""
                    $stepHalted = $false

                    # 0-Token Orchestrator-Supplied Image Handshake Preflight Gate (v4.7+ Two-Mode)
                    # Mode 1 ("orchestrator", default):
                    #   - First pass (no prior promptSpec blockers yet): DO NOT block at t=0; allow Builder CLI to inspect refs
                    #     and emit exact {targetPath, attachRefs, promptSpec} blockers into builder-result.json.
                    #   - Subsequent pass (promptSpec already exists on disk, plates still missing): block cleanly at 0 tokens.
                    # Mode 2 ("agent-turnaround"):
                    #   - If promptSpec exists and plates are missing, auto-dispatch turnaround-artist -> qa-turnaround before Blender.
                    $imageGenMode = if ($pipe.PSObject.Properties["imageGenMode"] -and -not [string]::IsNullOrWhiteSpace([string]$pipe.imageGenMode)) {
                        [string]$pipe.imageGenMode
                    } elseif ($null -ne $rolesCfg -and $rolesCfg.PSObject.Properties["defaultImageGenMode"] -and -not [string]::IsNullOrWhiteSpace([string]$rolesCfg.defaultImageGenMode)) {
                        [string]$rolesCfg.defaultImageGenMode
                    } else {
                        "orchestrator"
                    }

                    $missingRefGlobs = [System.Collections.Generic.List[string]]::new()
                    if ($step.PSObject.Properties["qa"] -and $null -ne $step.qa) {
                        $preflightRefs = if ($step.qa.PSObject.Properties["refFiles"] -and $null -ne $step.qa.refFiles) { @($step.qa.refFiles) } elseif ($step.qa.PSObject.Properties["refPaths"] -and $null -ne $step.qa.refPaths) { @($step.qa.refPaths) } else { @() }
                        foreach ($rg in $preflightRefs) {
                            $rgStr = [string]$rg
                            if ($rgStr -match '(?i)(^|[\\/])(turnarounds?|raw-plates?)([\\/]|$)') {
                                $fullGlob = if ([System.IO.Path]::IsPathRooted($rgStr)) { $rgStr } else { Join-Path $execProjectPath $rgStr }
                                $matched = @(Get-ChildItem -Path $fullGlob -File -ErrorAction SilentlyContinue)
                                if ($matched.Count -eq 0) {
                                    $missingRefGlobs.Add($rgStr)
                                }
                            }
                        }
                    }

                    # Check whether a prior ref-analysis promptSpec already exists for this step
                    $priorPromptSpecFile = ""
                    $stepRunsDir = Join-Path $RunsRoot $sId
                    if (Test-Path $stepRunsDir) {
                        $attemptDirs = @(Get-ChildItem -Path $stepRunsDir -Directory -Filter "attempt-*" -ErrorAction SilentlyContinue | Sort-Object Name -Descending)
                        foreach ($ad in $attemptDirs) {
                            $candRes = Join-Path $ad.FullName "builder-result.json"
                            if (Test-Path $candRes) {
                                try {
                                    $candRaw = Get-Content -LiteralPath $candRes -Raw -Encoding UTF8 | ConvertFrom-Json
                                    $candBlockers = $null
                                    if ($candRaw.PSObject.Properties["structured_output"] -and $null -ne $candRaw.structured_output -and $candRaw.structured_output.PSObject.Properties["blockers"]) {
                                        $candBlockers = @($candRaw.structured_output.blockers)
                                    } elseif ($candRaw.PSObject.Properties["blockers"]) {
                                        $candBlockers = @($candRaw.blockers)
                                    }
                                    if ($null -ne $candBlockers -and $candBlockers.Count -gt 0 -and (($candBlockers -join " ") -match "promptSpec")) {
                                        $priorPromptSpecFile = $candRes
                                        break
                                    }
                                } catch { }
                            }
                        }
                    }

                    if ($missingRefGlobs.Count -gt 0) {
                        if ([string]::IsNullOrWhiteSpace($priorPromptSpecFile)) {
                            Write-Host "[$(Get-Date -Format 'HH:mm:ss')] [Preflight:$sId] Missing turnaround plates AND no promptSpec emitted yet -> letting Builder CLI inspect refs & emit promptSpec blockers first (mode=$imageGenMode)." -ForegroundColor Cyan
                        } elseif ($imageGenMode -eq "agent-turnaround" -and $null -ne $rolesCfg -and $rolesCfg.roles.PSObject.Properties["turnaround-artist"]) {
                            Write-Host "[$(Get-Date -Format 'HH:mm:ss')] [Preflight:$sId] imageGenMode=agent-turnaround -> dispatching turnaround-artist + qa-turnaround using $priorPromptSpecFile" -ForegroundColor Magenta
                            $taRoleMeta = $rolesCfg.roles."turnaround-artist"
                            $taAttempt = New-AttemptDir -RunsRootDir $RunsRoot -StepId "${sId}__turnaround"
                            $taPrompt = "Generate and stage ALL missing turnaround sheets and raw PBR/cutout plates defined in blockers inside '$priorPromptSpecFile' using the configured image-generation tool/backend (NEVER fake with PIL/procedural noise or cropped ref photos). If no real image-generation tool/API is available in this CLI environment, immediately return status='blocked' explaining that no image backend is configured."
                            $taResPath = Join-Path $taAttempt.path "builder-result.json"
                            $taErrPath = Join-Path $taAttempt.path "builder.stderr.log"
                            $taModel = if ($taRoleMeta.PSObject.Properties["model"] -and $taRoleMeta.model) { [string]$taRoleMeta.model } else { $defaultModel }
                            $taEffort = if ($taRoleMeta.PSObject.Properties["effort"] -and $taRoleMeta.effort) { [string]$taRoleMeta.effort } else { "high" }
                            $taRes = Invoke-AgyBuilder -StepId "${sId}__turnaround" -ExecProjectPath $execProjectPath -TaskFileRel $sTaskFile -TaskPrompt $taPrompt -AttemptPath $taAttempt.path -Mode "accept-edits" -Effort $taEffort -Model $taModel -Timeout $defaultTimeout -ExtraAddDirs $extraDirs -OutResultPath $taResPath -OutStderrPath $taErrPath -RoleName "turnaround-artist" -RoleMeta $taRoleMeta -QaFeedbackFile ""
                            # Re-verify whether missing globs are now satisfied
                            $stillMissing = [System.Collections.Generic.List[string]]::new()
                            foreach ($rgStr in $missingRefGlobs) {
                                $fullGlob = if ([System.IO.Path]::IsPathRooted($rgStr)) { $rgStr } else { Join-Path $execProjectPath $rgStr }
                                if (@(Get-ChildItem -Path $fullGlob -File -ErrorAction SilentlyContinue).Count -eq 0) {
                                    $stillMissing.Add($rgStr)
                                }
                            }
                            if ($taRes.status -ne "done" -or $stillMissing.Count -gt 0) {
                                $missMsg = "Agent Turnaround could not stage missing plates (" + ($stillMissing -join ", ") + "). PromptSpec: $priorPromptSpecFile"
                                Write-Host "[$(Get-Date -Format 'HH:mm:ss')] [Preflight:$sId] BLOCKED -- $missMsg" -ForegroundColor Yellow
                                $step | Add-Member -NotePropertyName "status" -NotePropertyValue "blocked" -Force
                                $step | Add-Member -NotePropertyName "builderStatus" -NotePropertyValue "blocked" -Force
                                $step | Add-Member -NotePropertyName "builderError" -NotePropertyValue $missMsg -Force
                                $step | Add-Member -NotePropertyName "qaNextAction" -NotePropertyValue "Configure CLI image backend or switch imageGenMode to 'orchestrator' and stage plates from $priorPromptSpecFile." -Force
                                $step | Add-Member -NotePropertyName "finishedAt" -NotePropertyValue (Get-Date -Format "o") -Force
                                $pipeStatus = "blocked"
                                $pipeExitCode = 2
                                Save-JsonAtomic -Path $PipelineJsonPath -Object $pipe
                                $stepHalted = $true
                                continue
                            }
                        } else {
                            $missMsg = "Orchestrator Image Handshake required (0 tokens spent; promptSpec ready at $priorPromptSpecFile): missing turnaround/ref plates matching: " + ($missingRefGlobs -join ", ")
                            Write-Host "[$(Get-Date -Format 'HH:mm:ss')] [Preflight:$sId] BLOCKED -- $missMsg" -ForegroundColor Yellow
                            $step | Add-Member -NotePropertyName "status" -NotePropertyValue "blocked" -Force
                            $step | Add-Member -NotePropertyName "builderStatus" -NotePropertyValue "blocked" -Force
                            $step | Add-Member -NotePropertyName "builderError" -NotePropertyValue $missMsg -Force
                            $step | Add-Member -NotePropertyName "qaNextAction" -NotePropertyValue "Generate & stage missing plates using promptSpec in $priorPromptSpecFile, then requeue step." -Force
                            $step | Add-Member -NotePropertyName "finishedAt" -NotePropertyValue (Get-Date -Format "o") -Force
                            $pipeStatus = "blocked"
                            $pipeExitCode = 2
                            Save-JsonAtomic -Path $PipelineJsonPath -Object $pipe
                            $stepHalted = $true
                            continue
                        }
                    }

                    while ($true) {
                        $attemptInfo = New-AttemptDir -RunsRootDir $RunsRoot -StepId $sId
                        $prevQaFails = if ($step.PSObject.Properties["qaFailCount"] -and $null -ne $step.qaFailCount) { [int]$step.qaFailCount } else { 0 }
                        $curEffort = $sEffort
                        if ([string]::IsNullOrWhiteSpace($curEffort) -and ($attemptInfo.number -ge 2 -or $prevQaFails -ge 1)) {
                            $retryEff = if ($null -ne $rolesCfg -and $rolesCfg.PSObject.Properties["retryEffort"] -and $rolesCfg.retryEffort) { [string]$rolesCfg.retryEffort } else { "medium" }
                            $curEffort = $retryEff
                        } elseif ($prevQaFails -ge 1 -and -not [string]::IsNullOrWhiteSpace($qaFeedbackPath)) {
                            $retryEff = if ($null -ne $rolesCfg -and $rolesCfg.PSObject.Properties["retryEffort"] -and $rolesCfg.retryEffort) { [string]$rolesCfg.retryEffort } else { "medium" }
                            $curEffort = $retryEff
                        }
                        $step | Add-Member -NotePropertyName "status" -NotePropertyValue "running" -Force
                        $step | Add-Member -NotePropertyName "startedAt" -NotePropertyValue (Get-Date -Format "o") -Force
                        $step | Add-Member -NotePropertyName "lastAttemptDir" -NotePropertyValue $attemptInfo.relPath -Force
                        Save-JsonAtomic -Path $PipelineJsonPath -Object $pipe

                        $stepResultPath = Join-Path $attemptInfo.path "builder-result.json"
                        $stepStderrPath = Join-Path $attemptInfo.path "builder.stderr.log"
                        $bRes = Invoke-AgyBuilder -StepId $sId -ExecProjectPath $execProjectPath -TaskFileRel $sTaskFile -TaskPrompt $sTaskPrompt -AttemptPath $attemptInfo.path -Mode $sMode -Effort $curEffort -Model $sModel -Timeout $defaultTimeout -ExtraAddDirs $extraDirs -OutResultPath $stepResultPath -OutStderrPath $stepStderrPath -RoleName $sRole -RoleMeta $roleMeta -QaFeedbackFile $qaFeedbackPath

                        $step | Add-Member -NotePropertyName "builderStatus" -NotePropertyValue $bRes.status -Force
                        $step | Add-Member -NotePropertyName "builderModel" -NotePropertyValue $bRes.modelUsed -Force
                        $step | Add-Member -NotePropertyName "builderEffort" -NotePropertyValue $bRes.effortUsed -Force
                        $step | Add-Member -NotePropertyName "builderDurationSeconds" -NotePropertyValue $bRes.durationSeconds -Force
                        $step | Add-Member -NotePropertyName "resultFile" -NotePropertyValue "$($attemptInfo.relPath)/builder-result.json" -Force
                        if ($bRes.error) { $step | Add-Member -NotePropertyName "builderError" -NotePropertyValue $bRes.error -Force }

                        if ($bRes.status -ne "done") {
                            $step | Add-Member -NotePropertyName "status" -NotePropertyValue $bRes.status -Force
                            $step | Add-Member -NotePropertyName "finishedAt" -NotePropertyValue (Get-Date -Format "o") -Force
                            $pipeStatus = $bRes.status
                            $pipeExitCode = $bRes.exitCode
                            Save-JsonAtomic -Path $PipelineJsonPath -Object $pipe
                            $stepHalted = $true
                            break
                        }

                        # Run Per-Stage 6-Layer Isolated Blind QA Gate (persisted in runs/<stepId>/attempt-XX/qa-sandbox/)
                        if ($step.PSObject.Properties["qa"] -and $null -ne $step.qa) {
                            $qaRes = Invoke-IsolatedBlindQa -StepId $sId -ExecProjectPath $execProjectPath -QaSpec $step.qa -FallbackQaRole $pairedQa -PipelineQaModel $pipelineQaModel -DefaultModel $sModel -RolesCfg $rolesCfg -AttemptInfo $attemptInfo -BuilderArtifacts $bRes.qaArtifacts
                            $step | Add-Member -NotePropertyName "qaVerdict" -NotePropertyValue $qaRes.verdict -Force
                            $step | Add-Member -NotePropertyName "qaModel" -NotePropertyValue $qaRes.modelUsed -Force
                            $step | Add-Member -NotePropertyName "qaDurationSeconds" -NotePropertyValue $qaRes.durationSeconds -Force
                            $step | Add-Member -NotePropertyName "qaReportFile" -NotePropertyValue "$($attemptInfo.relPath)/qa-report.json" -Force
                            $step | Add-Member -NotePropertyName "qaSandboxDir" -NotePropertyValue $qaRes.sandboxRelPath -Force
                            $step | Add-Member -NotePropertyName "qaSummary" -NotePropertyValue $qaRes.summary -Force

                            if ($qaRes.verdict -ne "PASS") {
                                $failCount = if ($step.PSObject.Properties["qaFailCount"] -and $null -ne $step.qaFailCount) { [int]$step.qaFailCount + 1 } else { 1 }
                                $step | Add-Member -NotePropertyName "qaFailCount" -NotePropertyValue $failCount -Force
                                $hitCap = ($maxQaRetries -gt 0 -and $failCount -ge $maxQaRetries)

                                if ($autoRetryOnQaFail -and -not $hitCap) {
                                    $fbLines = [System.Collections.Generic.List[string]]::new()
                                    $fbLines.Add("# Blind QA Auto-Retry Feedback (Step: $sId | Fail $failCount/$maxQaRetries | From: $($attemptInfo.relPath))")
                                    $fbLines.Add("")
                                    $fbLines.Add("## QA Summary")
                                    $fbLines.Add($qaRes.summary)
                                    $fbLines.Add("")
                                    $fbLines.Add("## Required Defect Fixes")
                                    if ($null -ne $qaRes.defects -and $qaRes.defects.Count -gt 0) {
                                        foreach ($d in $qaRes.defects) {
                                            $dId = if ($d.PSObject.Properties["id"]) { [string]$d.id } else { "DEF" }
                                            $dSev = if ($d.PSObject.Properties["severity"]) { [string]$d.severity } else { "major" }
                                            $dReg = if ($d.PSObject.Properties["region"]) { [string]$d.region } else { "" }
                                            $dObs = if ($d.PSObject.Properties["observed"]) { [string]$d.observed } else { "" }
                                            $dExp = if ($d.PSObject.Properties["expected"]) { [string]$d.expected } else { "" }
                                            $dFix = if ($d.PSObject.Properties["fixHint"]) { [string]$d.fixHint } else { "" }
                                            $fbLines.Add("### [$dId] ($dSev) -- $dReg")
                                            $fbLines.Add("- **Observed:** $dObs")
                                            $fbLines.Add("- **Expected:** $dExp")
                                            $fbLines.Add("- **Fix Hint:** $dFix")
                                            $fbLines.Add("")
                                        }
                                    } else {
                                        $fbLines.Add("- Inspect $($attemptInfo.relPath)/qa-report.json and resolve all reported failures.")
                                    }
                                    $qaFeedbackPath = Join-Path $attemptInfo.path "qa-feedback.md"
                                    [System.IO.File]::WriteAllText($qaFeedbackPath, ($fbLines -join "`n") + "`n", [System.Text.UTF8Encoding]::new($false))
                                    Write-Host "[$(Get-Date -Format 'HH:mm:ss')] [BlindQA:$sId] FAIL ($failCount/$maxQaRetries) -> auto-pushing defects back to Builder ($qaFeedbackPath)" -ForegroundColor Yellow
                                    $step | Add-Member -NotePropertyName "qaNextAction" -NotePropertyValue "Auto-retrying Builder with Blind QA feedback ($failCount/$maxQaRetries)." -Force
                                    Save-JsonAtomic -Path $PipelineJsonPath -Object $pipe
                                    continue
                                }

                                $failState = if ($hitCap) { "needs_human" } else { "qa_failed" }
                                $failMsg = if ($hitCap) {
                                    "Blind QA failed $failCount/$maxQaRetries attempts -> circuit breaker tripped; escalate to user via ask_question."
                                } else {
                                    "Blind QA failed ($failCount/$maxQaRetries) -> Orchestrator should patch task and requeue step."
                                }
                                Write-Host "[$(Get-Date -Format 'HH:mm:ss')] [BlindQA:$sId] FAIL ($failCount/$maxQaRetries) -> $failState" -ForegroundColor Red
                                $step | Add-Member -NotePropertyName "status" -NotePropertyValue $failState -Force
                                $step | Add-Member -NotePropertyName "qaNextAction" -NotePropertyValue $failMsg -Force
                                $step | Add-Member -NotePropertyName "finishedAt" -NotePropertyValue (Get-Date -Format "o") -Force
                                $pipeStatus = $failState
                                $pipeExitCode = if ($hitCap) { 4 } else { 3 }
                                Save-JsonAtomic -Path $PipelineJsonPath -Object $pipe
                                $stepHalted = $true
                                break
                            }
                            Write-Host "[$(Get-Date -Format 'HH:mm:ss')] [BlindQA:$sId] PASS ($($qaRes.durationSeconds)s, model=$($qaRes.modelUsed))" -ForegroundColor Green
                        }

                        $step | Add-Member -NotePropertyName "status" -NotePropertyValue "done" -Force
                        $step | Add-Member -NotePropertyName "finishedAt" -NotePropertyValue (Get-Date -Format "o") -Force
                        Save-JsonAtomic -Path $PipelineJsonPath -Object $pipe
                        break
                    }
                    if ($stepHalted -and $failPolicy -eq "halt-all") { break }
                }
            } catch {
                $pipeStatus = "failed"
                $pipeExitCode = 1
                $pipe | Add-Member -NotePropertyName "error" -NotePropertyValue $_.Exception.Message -Force
            }

            Capture-QuotaSnapshot -OutPath $QuotaAfterJsonPath
            $pipe | Add-Member -NotePropertyName "status" -NotePropertyValue $pipeStatus -Force
            $pipe | Add-Member -NotePropertyName "exitCode" -NotePropertyValue $pipeExitCode -Force
            $pipe | Add-Member -NotePropertyName "finishedAt" -NotePropertyValue (Get-Date -Format "o") -Force
            Save-JsonAtomic -Path $PipelineJsonPath -Object $pipe

            $pColor = if ($pipeStatus -eq "done") { "Green" } elseif ($pipeStatus -in @("qa_failed", "needs_human", "blocked")) { "Yellow" } else { "Red" }
            Write-Host "[$(Get-Date -Format 'HH:mm:ss')] Finished pipeline $pipeId -> $pipeStatus (exitCode=$pipeExitCode)" -ForegroundColor $pColor
            if ($Once) { exit $pipeExitCode }
        }
    }

    # =========================================================================
    # MODE B: Single-Task Dispatch (`artifacts/dispatch/task.json` + optional Blind QA)
    # =========================================================================
    if (-not $didWork -and (Test-Path -LiteralPath $TaskJsonPath)) {
        $task = $null
        try {
            $raw = [System.IO.File]::ReadAllText($TaskJsonPath, [System.Text.Encoding]::UTF8)
            if (-not [string]::IsNullOrWhiteSpace($raw)) { $task = $raw | ConvertFrom-Json }
        } catch {
            Write-Warning "[orchestrator] Failed to parse task.json (will retry): $($_.Exception.Message)"
        }

        if ($null -ne $task -and $task.PSObject.Properties["status"] -and $task.status -eq "queued") {
            $didWork = $true
            $rolesCfg = Get-RolesConfig
            $taskId = if ($task.PSObject.Properties["taskId"] -and $task.taskId) { [string]$task.taskId } else { "task-$(Get-Date -Format 'yyyyMMdd-HHmmss')" }
            $taskFileRel = if ($task.PSObject.Properties["taskFile"] -and $task.taskFile) { [string]$task.taskFile } else { "" }
            $taskPrompt = if ($task.PSObject.Properties["taskPrompt"] -and $task.taskPrompt) { [string]$task.taskPrompt } else { "" }
            if ([string]::IsNullOrWhiteSpace($taskFileRel) -and [string]::IsNullOrWhiteSpace($taskPrompt)) {
                $taskFileRel = "artifacts/dispatch/task.md"
            }
            $roleName = if ($task.PSObject.Properties["role"] -and $task.role) { [string]$task.role } else { "" }
            $roleMeta = Get-RoleMeta -RolesCfg $rolesCfg -RoleName $roleName
            $mode = if ($task.PSObject.Properties["mode"] -and $task.mode) { [string]$task.mode } else { "" }
            $effort = if ($task.PSObject.Properties["effort"] -and $task.effort) { [string]$task.effort } else { "" }
            $model = if ($task.PSObject.Properties["model"] -and $task.model) { [string]$task.model } else { "" }
            $timeout = if ($task.PSObject.Properties["timeout"] -and $task.timeout) { [string]$task.timeout } else { "0s" }
            $extraDirs = if ($task.PSObject.Properties["extraAddDirs"]) { $task.extraAddDirs } else { @() }
            $pairedQa = if ($null -ne $roleMeta -and $roleMeta.PSObject.Properties["pairedQa"]) { [string]$roleMeta.pairedQa } else { "" }
            $maxQaRetries = if ($task.PSObject.Properties["maxQaRetries"] -and $null -ne $task.maxQaRetries) {
                [int]$task.maxQaRetries
            } elseif ($null -ne $rolesCfg -and $rolesCfg.PSObject.Properties["defaultMaxQaRetries"]) {
                [int]$rolesCfg.defaultMaxQaRetries
            } else { 2 }

            $execProjectPath = $ProjectPath
            try {
                $execProjectPath = Resolve-TargetProjectPath -Obj $task -DefaultPath $ProjectPath
            } catch {
                $task | Add-Member -NotePropertyName "status" -NotePropertyValue "failed" -Force
                $task | Add-Member -NotePropertyName "finishedAt" -NotePropertyValue (Get-Date -Format "o") -Force
                $task | Add-Member -NotePropertyName "error" -NotePropertyValue $_.Exception.Message -Force
                Save-JsonAtomic -Path $TaskJsonPath -Object $task
                if ($Once) { exit 1 }
                Start-Sleep -Seconds $PollIntervalSeconds
                continue
            }

            $attemptInfo = New-AttemptDir -RunsRootDir $RunsRoot -StepId $taskId
            Write-Host "`n[$(Get-Date -Format 'HH:mm:ss')] Picked up queued task: $taskId (role=$($roleName -replace '^$','none'), $($attemptInfo.name))" -ForegroundColor Green
            $task | Add-Member -NotePropertyName "status" -NotePropertyValue "running" -Force
            $task | Add-Member -NotePropertyName "startedAt" -NotePropertyValue (Get-Date -Format "o") -Force
            $task | Add-Member -NotePropertyName "lastAttemptDir" -NotePropertyValue $attemptInfo.relPath -Force
            Save-JsonAtomic -Path $TaskJsonPath -Object $task

            Capture-QuotaSnapshot -OutPath $QuotaBeforeJsonPath
            $taskResultPath = Join-Path $attemptInfo.path "builder-result.json"
            $taskStderrPath = Join-Path $attemptInfo.path "builder.stderr.log"
            $bRes = Invoke-AgyBuilder -StepId $taskId -ExecProjectPath $execProjectPath -TaskFileRel $taskFileRel -TaskPrompt $taskPrompt -AttemptPath $attemptInfo.path -Mode $mode -Effort $effort -Model $model -Timeout $timeout -ExtraAddDirs $extraDirs -OutResultPath $taskResultPath -OutStderrPath $taskStderrPath -RoleName $roleName -RoleMeta $roleMeta

            $finalStatus = $bRes.status
            $exitCode = $bRes.exitCode
            $totalSec = $bRes.durationSeconds

            if ($finalStatus -eq "done" -and $task.PSObject.Properties["qa"] -and $null -ne $task.qa) {
                $qaRes = Invoke-IsolatedBlindQa -StepId $taskId -ExecProjectPath $execProjectPath -QaSpec $task.qa -FallbackQaRole $pairedQa -PipelineQaModel "" -DefaultModel $bRes.modelUsed -RolesCfg $rolesCfg -AttemptInfo $attemptInfo -BuilderArtifacts $bRes.qaArtifacts
                $totalSec = [math]::Round($totalSec + $qaRes.durationSeconds, 2)
                $task | Add-Member -NotePropertyName "qaVerdict" -NotePropertyValue $qaRes.verdict -Force
                $task | Add-Member -NotePropertyName "qaModel" -NotePropertyValue $qaRes.modelUsed -Force
                $task | Add-Member -NotePropertyName "qaReportFile" -NotePropertyValue "$($attemptInfo.relPath)/qa-report.json" -Force
                $task | Add-Member -NotePropertyName "qaSandboxDir" -NotePropertyValue $qaRes.sandboxRelPath -Force
                $task | Add-Member -NotePropertyName "qaSummary" -NotePropertyValue $qaRes.summary -Force
                if ($qaRes.verdict -ne "PASS") {
                    $failCount = if ($task.PSObject.Properties["qaFailCount"] -and $null -ne $task.qaFailCount) { [int]$task.qaFailCount + 1 } else { 1 }
                    $task | Add-Member -NotePropertyName "qaFailCount" -NotePropertyValue $failCount -Force
                    $hitCap = ($maxQaRetries -gt 0 -and $failCount -ge $maxQaRetries)
                    $finalStatus = if ($hitCap) { "needs_human" } else { "qa_failed" }
                    $exitCode = if ($hitCap) { 4 } else { 3 }
                }
            }

            Capture-QuotaSnapshot -OutPath $QuotaAfterJsonPath
            $task | Add-Member -NotePropertyName "status" -NotePropertyValue $finalStatus -Force
            $task | Add-Member -NotePropertyName "finishedAt" -NotePropertyValue (Get-Date -Format "o") -Force
            $task | Add-Member -NotePropertyName "exitCode" -NotePropertyValue $exitCode -Force
            $task | Add-Member -NotePropertyName "durationSeconds" -NotePropertyValue $totalSec -Force
            $task | Add-Member -NotePropertyName "builderModel" -NotePropertyValue $bRes.modelUsed -Force
            $task | Add-Member -NotePropertyName "resultFile" -NotePropertyValue "$($attemptInfo.relPath)/builder-result.json" -Force
            if ($bRes.error) { $task | Add-Member -NotePropertyName "error" -NotePropertyValue $bRes.error -Force }
            if (Test-Path -LiteralPath $QuotaBeforeJsonPath) { $task | Add-Member -NotePropertyName "quotaBeforeFile" -NotePropertyValue "artifacts/dispatch/quota/quota-before.json" -Force }
            if (Test-Path -LiteralPath $QuotaAfterJsonPath) { $task | Add-Member -NotePropertyName "quotaFile" -NotePropertyValue "artifacts/dispatch/quota/quota-after.json" -Force }
            Save-JsonAtomic -Path $TaskJsonPath -Object $task

            $color = if ($finalStatus -eq "done") { "Green" } elseif ($finalStatus -in @("qa_failed", "needs_human", "blocked")) { "Yellow" } else { "Red" }
            Write-Host "[$(Get-Date -Format 'HH:mm:ss')] Finished $taskId -> $finalStatus (exitCode=$exitCode, denied=$($bRes.deniedCount), ${totalSec}s)" -ForegroundColor $color
            if ($Once) { exit $exitCode }
        }
    }

    if ($Once -and -not $didWork) {
        Write-Host "[orchestrator] No queued task or pipeline found (-Once exiting)." -ForegroundColor Yellow
        exit 0
    }

    Start-Sleep -Seconds $PollIntervalSeconds
}
