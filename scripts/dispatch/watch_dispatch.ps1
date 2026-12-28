<#
.SYNOPSIS
    Unity Agent Workflow v4.1 — Local Dispatch Watcher with Role-Scoped Builders & %TEMP% Physically Isolated Blind QA Sandbox.

.DESCRIPTION
    Supports two dispatch contracts inside `<ProjectPath>\artifacts\dispatch\`:
      1. `pipeline.json` (multi-step specialist pipeline with per-step Blind QA Gate & circuit breaker)
      2. `task.json` (single-task dispatch, with optional `"role"` and `"qa"` Blind QA Gate)

    Key guarantees:
      - Reads `scripts/dispatch/roles/roles.json` for BOTH Builders (model, mode, effort, skills, lessons, pairedQa)
        AND QA Critics (skillFile, model, effort). Per-step JSON fields override role defaults.
      - Parses Builder `structured_output.status` (`blocked` / `failed` / `partial`) and halts immediately
        without wasting Blind QA quota.
      - Builds the Blind QA Sandbox OUTSIDE the Git repo & Unity project at `$env:TEMP\u3d-qa-sandbox\<stepId>-<stamp>\`,
        copies ONLY `qa-skill.md`, `ref/*`, and `evidence/*` (collision-safe, blocks raw mega-catalogs & docs),
        runs `agy -p` with `--mode plan --sandbox`, NO `--add-dir`, and read-only
        `qa-session-settings.json`, then deletes the temp sandbox (unless `-KeepQaSandbox` is passed).
      - Enforces `maxQaRetries` circuit breaker (default 2): stops with `status: "needs_human"` so the
        Orchestrator escalates via `ask_question` instead of looping endlessly.
#>
[CmdletBinding()]
param(
    [string]$ProjectPath = "",
    [int]$PollIntervalSeconds = 2,
    [switch]$AllowAllTools,
    [switch]$KeepQaSandbox,
    [switch]$Once
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$KitRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
if ([string]::IsNullOrWhiteSpace($ProjectPath)) {
    $ProjectPath = $KitRoot
} else {
    $ProjectPath = (Resolve-Path $ProjectPath).Path
}

$DispatchDir = Join-Path $ProjectPath "artifacts\dispatch"
$TaskJsonPath = Join-Path $DispatchDir "task.json"
$PipelineJsonPath = Join-Path $DispatchDir "pipeline.json"
$ResultJsonPath = Join-Path $DispatchDir "result.json"
$QuotaBeforeJsonPath = Join-Path $DispatchDir "quota-before.json"
$QuotaJsonPath = Join-Path $DispatchDir "quota.json"
$StderrLogPath = Join-Path $DispatchDir "last-run.stderr.log"
$SchemaPath = Join-Path $KitRoot "artifacts\dispatch\result-schema.json"
$QaSchemaPath = Join-Path $KitRoot "scripts\dispatch\qa-report-schema.json"
$SessionSettingsPath = Join-Path $KitRoot "scripts\dispatch\agy-session-settings.json"
$QaSessionSettingsPath = Join-Path $KitRoot "scripts\dispatch\qa-session-settings.json"
$RolesConfigPath = Join-Path $KitRoot "scripts\dispatch\roles\roles.json"

if (-not (Test-Path $DispatchDir)) {
    New-Item -ItemType Directory -Path $DispatchDir -Force | Out-Null
}
if (-not (Test-Path $SchemaPath)) {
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

$AllowedModes = @("accept-edits", "auto", "plan")
$AllowedEfforts = @("none", "low", "medium", "high", "xhigh", "max")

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
    $tmp = "$Path.tmp"
    $json = $Object | ConvertTo-Json -Depth 12
    [System.IO.File]::WriteAllText($tmp, $json + "`n", [System.Text.UTF8Encoding]::new($false))
    Move-Item -Path $tmp -Destination $Path -Force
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
    if (Test-Path $RolesConfigPath) {
        try {
            return ([System.IO.File]::ReadAllText($RolesConfigPath, [System.Text.Encoding]::UTF8) | ConvertFrom-Json)
        } catch {}
    }
    return $null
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
        if (-not (Test-Path $req)) {
            throw "Target projectPath not found: $req"
        }
        return (Resolve-Path $req).Path
    }
    return $DefaultPath
}

function Invoke-AgyBuilder {
    param(
        [string]$StepId,
        [string]$ExecProjectPath,
        [string]$TaskFileRel,
        [string]$Mode,
        [string]$Effort,
        [string]$Model,
        [string]$Timeout,
        [object]$ExtraAddDirs,
        [string]$OutResultPath,
        [string]$OutStderrPath,
        [string]$RoleName = "",
        [object]$RoleMeta = $null
    )

    # Apply roles.json defaults when step/task omitted explicit overrides
    if ([string]::IsNullOrWhiteSpace($Mode) -and $null -ne $RoleMeta -and $RoleMeta.PSObject.Properties["mode"]) {
        $Mode = [string]$RoleMeta.mode
    }
    if ([string]::IsNullOrWhiteSpace($Effort) -and $null -ne $RoleMeta -and $RoleMeta.PSObject.Properties["effort"]) {
        $Effort = [string]$RoleMeta.effort
    }
    if ([string]::IsNullOrWhiteSpace($Model) -and $null -ne $RoleMeta -and $RoleMeta.PSObject.Properties["model"]) {
        $Model = [string]$RoleMeta.model
    }
    if ($AllowedModes -notcontains $Mode) { $Mode = "accept-edits" }
    if ($AllowedEfforts -notcontains $Effort) { $Effort = "medium" }

    $taskFileAbs = if ([System.IO.Path]::IsPathRooted($TaskFileRel)) { $TaskFileRel } else { Join-Path $ProjectPath $TaskFileRel }
    if (-not (Test-Path $taskFileAbs)) {
        return [pscustomobject]@{ status = "failed"; exitCode = 1; deniedCount = 0; durationSeconds = 0; error = "Task markdown file not found: $taskFileAbs" }
    }

    $taskFileForPrompt = if ($ExecProjectPath.TrimEnd('\') -ieq $ProjectPath.TrimEnd('\')) { $TaskFileRel } else { $taskFileAbs }
    $roleContract = ""
    if (-not [string]::IsNullOrWhiteSpace($RoleName)) {
        $skillCsv = if ($null -ne $RoleMeta -and $RoleMeta.PSObject.Properties["skills"]) { ($RoleMeta.skills -join ", ") } else { "" }
        $lessonCsv = if ($null -ne $RoleMeta -and $RoleMeta.PSObject.Properties["lessons"]) { ($RoleMeta.lessons -join ", ") } else { "" }
        $roleContract = "[Role: $RoleName"
        if ($skillCsv) { $roleContract += " | Allowed Skills: $skillCsv" }
        if ($lessonCsv) { $roleContract += " | Lessons: $lessonCsv" }
        $roleContract += "] "
    }
    $promptText = "${roleContract}Execute the dispatched task in '$taskFileForPrompt' (taskId: $StepId). Follow rules/AGENTS.md strictly (Blender-only for all 3D mesh generation, zero C# procedural meshes; use `$env:BLENDER_BIN` or `blender`), load ONLY the allowed role/task skills and lessons, run all required checks, and return ONLY a valid JSON object matching the provided schema."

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
            if (-not [string]::IsNullOrWhiteSpace([string]$d) -and (Test-Path ([string]$d))) {
                $argsList.Add("--add-dir"); $argsList.Add((Resolve-Path ([string]$d)).Path)
            }
        }
    }
    if (-not [string]::IsNullOrWhiteSpace($Model)) {
        $argsList.Add("--model"); $argsList.Add($Model)
    }
    if (-not [string]::IsNullOrWhiteSpace($Timeout) -and $Timeout -ne "0s") {
        $argsList.Add("--print-timeout"); $argsList.Add($Timeout)
    }
    if ($AllowAllTools) {
        $argsList.Add("--dangerously-skip-permissions")
    } elseif (Test-Path $SessionSettingsPath) {
        $argsList.Add("--settings"); $argsList.Add($SessionSettingsPath)
    }

    $sw = [System.Diagnostics.Stopwatch]::StartNew()
    $exitCode = 1
    Push-Location $ExecProjectPath
    try {
        $modelDisplay = if ([string]::IsNullOrWhiteSpace($Model)) { "default" } else { $Model }
        Write-Host "[$(Get-Date -Format 'HH:mm:ss')] [Builder:$StepId] role=$($RoleName -replace '^$','none') model=$modelDisplay mode=$Mode effort=$Effort" -ForegroundColor DarkGray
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
    if ($exitCode -eq 0 -and (Test-Path $OutResultPath)) {
        try {
            $resObj = [System.IO.File]::ReadAllText($OutResultPath, [System.Text.Encoding]::UTF8) | ConvertFrom-Json
            if ($resObj.PSObject.Properties["denied_actions"] -and $null -ne $resObj.denied_actions -and $resObj.denied_actions.Count -gt 0) {
                $deniedCount = $resObj.denied_actions.Count
                $finalStatus = "blocked"
                $exitCode = 2
                $errMsg = "Builder had $deniedCount denied action(s)."
            }
            # Inspect Builder structured_output.status so blocked/failed/partial halts BEFORE wasting Blind QA quota!
            $payload = if ($resObj.PSObject.Properties["structured_output"] -and $null -ne $resObj.structured_output) { $resObj.structured_output } else { $resObj }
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
        error = $errMsg
    }
}

function Copy-SandboxItems {
    param(
        [string]$BaseDir,
        [object]$PathsOrGlobs,
        [string]$DestDir
    )
    if ($null -eq $PathsOrGlobs) { return 0 }
    if (-not (Test-Path $DestDir)) {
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
            # Block accidental leakage of docs, rules, raw mega-catalogs, task briefs, or builder logs into QA sandbox
            if ($f.Name -match '^(AGENTS|SCENE_CONTEXT|task|result|production-plan|ai-asset-report|asset-library-catalog|ref-catalog)\.(md|json)$') {
                if ($f.Name -ne 'ai-asset-report.md') { continue }
            }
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

function Invoke-IsolatedBlindQa {
    param(
        [string]$StepId,
        [string]$ExecProjectPath,
        [object]$QaSpec,
        [string]$FallbackQaRole,
        [string]$PipelineQaModel,
        [string]$DefaultModel,
        [object]$RolesCfg
    )

    if (-not (Test-Path $QaSchemaPath)) {
        return [pscustomobject]@{ verdict = "FAIL"; exitCode = 1; reportPath = ""; durationSeconds = 0; modelUsed = ""; summary = "Missing qa-report-schema.json at $QaSchemaPath" }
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
    # Model precedence for Blind QA: qa.model > roles.json critic model > pipeline.qaModel > fallback
    $qaModel = if ($QaSpec.PSObject.Properties["model"] -and $QaSpec.model) {
        [string]$QaSpec.model
    } elseif ($null -ne $criticMeta -and $criticMeta.PSObject.Properties["model"] -and $criticMeta.model) {
        [string]$criticMeta.model
    } elseif (-not [string]::IsNullOrWhiteSpace($PipelineQaModel)) {
        $PipelineQaModel
    } else {
        $DefaultModel
    }

    $skillRel = "scripts/dispatch/qa-skills/$qaRole.md"
    $stageName = "level-assembly"
    if ($null -ne $criticMeta) {
        if ($criticMeta.PSObject.Properties["skillFile"]) { $skillRel = [string]$criticMeta.skillFile }
        if ($criticMeta.PSObject.Properties["stage"]) { $stageName = [string]$criticMeta.stage }
    }
    $skillAbs = Join-Path $KitRoot $skillRel
    if (-not (Test-Path $skillAbs)) {
        return [pscustomobject]@{ verdict = "FAIL"; exitCode = 1; reportPath = ""; durationSeconds = 0; modelUsed = $qaModel; summary = "Missing QA skill file: $skillAbs" }
    }

    # Build physically isolated ephemeral sandbox OUTSIDE Git repo & Unity project (%TEMP%\u3d-qa-sandbox\...)
    $safeStep = ($StepId -replace '[^A-Za-z0-9_-]', '_')
    $stamp = Get-Date -Format "yyyyMMdd-HHmmss"
    $sandboxRoot = Join-Path ([System.IO.Path]::GetTempPath()) "u3d-qa-sandbox"
    $sandboxDir = Join-Path $sandboxRoot "${safeStep}-${stamp}"
    if (Test-Path $sandboxDir) {
        Remove-Item -LiteralPath $sandboxDir -Recurse -Force
    }
    $refDir = Join-Path $sandboxDir "ref"
    $evidenceDir = Join-Path $sandboxDir "evidence"
    New-Item -ItemType Directory -Path $refDir -Force | Out-Null
    New-Item -ItemType Directory -Path $evidenceDir -Force | Out-Null

    $qaReportPath = Join-Path $DispatchDir "qa-report-$StepId.json"
    $qaStderrPath = Join-Path $DispatchDir "qa-stderr-$StepId.log"

    $sw = [System.Diagnostics.Stopwatch]::StartNew()
    $exitCode = 1
    $qaRawOut = ""
    try {
        Copy-Item -LiteralPath $skillAbs -Destination (Join-Path $sandboxDir "qa-skill.md") -Force
        $refCount = Copy-SandboxItems -BaseDir $ExecProjectPath -PathsOrGlobs ($QaSpec.refFiles) -DestDir $refDir
        $evCount = Copy-SandboxItems -BaseDir $ExecProjectPath -PathsOrGlobs ($QaSpec.evidenceFiles) -DestDir $evidenceDir

        if ($evCount -eq 0) {
            $missingReport = [ordered]@{
                stepId = $StepId
                stage = $stageName
                qaSkill = $qaRole
                verdict = "FAIL"
                summary = "No evidence files found to stage into Blind QA Sandbox."
                evidenceReviewed = @()
                defects = @(
                    [ordered]@{
                        id = "QA-MISSING-EVIDENCE"
                        severity = "blocker"
                        evidenceImage = "none"
                        region = "sandbox/evidence"
                        observed = "0 evidence files matched qa.evidenceFiles."
                        expected = "All required renders and raw audit JSONs present."
                        fixHint = "Ensure Builder writes required QA PNGs and audit JSONs to the declared evidence paths."
                    }
                )
            }
            Save-JsonAtomic -Path $qaReportPath -Object $missingReport
            return [pscustomobject]@{ verdict = "FAIL"; exitCode = 0; reportPath = $qaReportPath; durationSeconds = 0; modelUsed = $qaModel; summary = $missingReport.summary }
        }

        $qaPrompt = "You are running in a physically isolated Blind QA Sandbox for stepId '$StepId' (stage: '$stageName', qaSkill: '$qaRole'). Read 'qa-skill.md' first, then inspect ALL files inside 'ref/' ($refCount files) and 'evidence/' ($evCount files) using your file-reading tools. Do NOT attempt to access any path outside this working directory. Judge strictly and objectively. Return ONLY valid JSON matching the provided schema."

        $argsList = [System.Collections.Generic.List[string]]::new()
        $argsList.Add("-p"); $argsList.Add($qaPrompt)
        $argsList.Add("--mode"); $argsList.Add("plan")
        $argsList.Add("--sandbox")
        if (-not (Test-ModelHasPinnedEffort -ModelName $qaModel)) {
            $argsList.Add("--effort"); $argsList.Add($qaEffort)
        }
        $argsList.Add("--output-format"); $argsList.Add("json")
        $argsList.Add("--json-schema"); $argsList.Add($QaSchemaPath)
        # CRITICAL ISOLATION: NO --add-dir, NEVER --dangerously-skip-permissions, CWD = %TEMP%\u3d-qa-sandbox\...
        if (Test-Path $QaSessionSettingsPath) {
            $argsList.Add("--settings"); $argsList.Add($QaSessionSettingsPath)
        }
        if (-not [string]::IsNullOrWhiteSpace($qaModel)) {
            $argsList.Add("--model"); $argsList.Add($qaModel)
        }

        Push-Location $sandboxDir
        try {
            $qaModelDisplay = if ([string]::IsNullOrWhiteSpace($qaModel)) { "default" } else { $qaModel }
            Write-Host "[$(Get-Date -Format 'HH:mm:ss')] [BlindQA:$qaRole] Staging $refCount ref + $evCount evidence -> %TEMP% sandbox (model=$qaModelDisplay, effort=$qaEffort)" -ForegroundColor Magenta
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
        if (-not $KeepQaSandbox -and (Test-Path $sandboxDir)) {
            Remove-Item -LiteralPath $sandboxDir -Recurse -Force -ErrorAction SilentlyContinue
        }
    }

    $verdict = "FAIL"
    $summary = "Blind QA execution failed (exitCode=$exitCode)."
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
        } catch {
            $verdict = "FAIL"
            $summary = "Failed to parse Blind QA JSON output."
        }
    }

    return [pscustomobject]@{
        verdict = $verdict
        exitCode = $exitCode
        reportPath = $qaReportPath
        durationSeconds = [math]::Round($sw.Elapsed.TotalSeconds, 2)
        modelUsed = $qaModel
        summary = $summary
    }
}

Write-Host "============================================================" -ForegroundColor DarkCyan
Write-Host " Unity Agent Workflow v4.1 - Specialist + Blind QA Watcher" -ForegroundColor Cyan
Write-Host " Kit Root     : $KitRoot"
Write-Host " Project Path : $ProjectPath"
Write-Host " agy CLI      : $AgyExe"
Write-Host " Blender CLI  : $(if ($BlenderExe) { $BlenderExe } else { 'NOT FOUND (install Blender 5.2+ or set BLENDER_BIN)' })"
Write-Host " QA Sandbox   : $(Join-Path ([System.IO.Path]::GetTempPath()) 'u3d-qa-sandbox') (ephemeral, --sandbox)"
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
                Write-Host "[$(Get-Date -Format 'HH:mm:ss')] [dispatch] watch_dispatch.ps1 updated on disk -> exiting with code 42 for auto-reload..." -ForegroundColor Cyan
                exit 42
            }
        } catch {}
    }

    $didWork = $false

    # =========================================================================
    # MODE A: v4.1 Specialist Pipeline (`artifacts/dispatch/pipeline.json`)
    # =========================================================================
    if (Test-Path $PipelineJsonPath) {
        $pipe = $null
        try {
            $rawP = [System.IO.File]::ReadAllText($PipelineJsonPath, [System.Text.Encoding]::UTF8)
            if (-not [string]::IsNullOrWhiteSpace($rawP)) { $pipe = $rawP | ConvertFrom-Json }
        } catch {
            Write-Warning "[dispatch] Failed to parse pipeline.json: $($_.Exception.Message)"
        }

        if ($null -ne $pipe -and $pipe.PSObject.Properties["status"] -and $pipe.status -eq "queued") {
            $didWork = $true
            $rolesCfg = Get-RolesConfig
            $pipeId = if ($pipe.PSObject.Properties["pipelineId"]) { [string]$pipe.pipelineId } else { "pipe-$(Get-Date -Format 'yyyyMMdd-HHmmss')" }
            Write-Host "`n[$(Get-Date -Format 'HH:mm:ss')] Picked up v4.1 pipeline: $pipeId" -ForegroundColor Green

            $pipe | Add-Member -NotePropertyName "status" -NotePropertyValue "running" -Force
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

                foreach ($step in $pipe.steps) {
                    if ($step.PSObject.Properties["status"] -and $step.status -eq "done") { continue }
                    $sId = [string]$step.stepId
                    $sRole = if ($step.PSObject.Properties["role"]) { [string]$step.role } else { "" }
                    $roleMeta = Get-RoleMeta -RolesCfg $rolesCfg -RoleName $sRole
                    $sTaskFile = [string]$step.taskFile
                    $sMode = if ($step.PSObject.Properties["mode"] -and $step.mode) { [string]$step.mode } else { "" }
                    $sEffort = if ($step.PSObject.Properties["effort"] -and $step.effort) { [string]$step.effort } else { "" }
                    # Builder model precedence: step.model > roles.json role model > pipeline.model
                    $sModel = if ($step.PSObject.Properties["model"] -and $step.model) {
                        [string]$step.model
                    } elseif ($null -ne $roleMeta -and $roleMeta.PSObject.Properties["model"] -and $roleMeta.model) {
                        [string]$roleMeta.model
                    } else {
                        $defaultModel
                    }
                    $pairedQa = if ($null -ne $roleMeta -and $roleMeta.PSObject.Properties["pairedQa"]) { [string]$roleMeta.pairedQa } else { "" }

                    $step | Add-Member -NotePropertyName "status" -NotePropertyValue "running" -Force
                    $step | Add-Member -NotePropertyName "startedAt" -NotePropertyValue (Get-Date -Format "o") -Force
                    Save-JsonAtomic -Path $PipelineJsonPath -Object $pipe

                    $stepResultPath = Join-Path $DispatchDir "result-$sId.json"
                    $stepStderrPath = Join-Path $DispatchDir "stderr-$sId.log"
                    $bRes = Invoke-AgyBuilder -StepId $sId -ExecProjectPath $execProjectPath -TaskFileRel $sTaskFile -Mode $sMode -Effort $sEffort -Model $sModel -Timeout $defaultTimeout -ExtraAddDirs $extraDirs -OutResultPath $stepResultPath -OutStderrPath $stepStderrPath -RoleName $sRole -RoleMeta $roleMeta

                    $step | Add-Member -NotePropertyName "builderStatus" -NotePropertyValue $bRes.status -Force
                    $step | Add-Member -NotePropertyName "builderModel" -NotePropertyValue $bRes.modelUsed -Force
                    $step | Add-Member -NotePropertyName "builderDurationSeconds" -NotePropertyValue $bRes.durationSeconds -Force
                    $step | Add-Member -NotePropertyName "resultFile" -NotePropertyValue "artifacts/dispatch/result-$sId.json" -Force
                    if ($bRes.error) { $step | Add-Member -NotePropertyName "builderError" -NotePropertyValue $bRes.error -Force }

                    if ($bRes.status -ne "done") {
                        $step | Add-Member -NotePropertyName "status" -NotePropertyValue $bRes.status -Force
                        $step | Add-Member -NotePropertyName "finishedAt" -NotePropertyValue (Get-Date -Format "o") -Force
                        $pipeStatus = $bRes.status
                        $pipeExitCode = $bRes.exitCode
                        Save-JsonAtomic -Path $PipelineJsonPath -Object $pipe
                        break
                    }

                    # Run Per-Stage Physically Isolated Blind QA Gate if configured
                    if ($step.PSObject.Properties["qa"] -and $null -ne $step.qa) {
                        $qaRes = Invoke-IsolatedBlindQa -StepId $sId -ExecProjectPath $execProjectPath -QaSpec $step.qa -FallbackQaRole $pairedQa -PipelineQaModel $pipelineQaModel -DefaultModel $sModel -RolesCfg $rolesCfg
                        $step | Add-Member -NotePropertyName "qaVerdict" -NotePropertyValue $qaRes.verdict -Force
                        $step | Add-Member -NotePropertyName "qaModel" -NotePropertyValue $qaRes.modelUsed -Force
                        $step | Add-Member -NotePropertyName "qaDurationSeconds" -NotePropertyValue $qaRes.durationSeconds -Force
                        $step | Add-Member -NotePropertyName "qaReportFile" -NotePropertyValue "artifacts/dispatch/qa-report-$sId.json" -Force
                        $step | Add-Member -NotePropertyName "qaSummary" -NotePropertyValue $qaRes.summary -Force

                        if ($qaRes.verdict -ne "PASS") {
                            $failCount = if ($step.PSObject.Properties["qaFailCount"] -and $null -ne $step.qaFailCount) { [int]$step.qaFailCount + 1 } else { 1 }
                            $step | Add-Member -NotePropertyName "qaFailCount" -NotePropertyValue $failCount -Force
                            $hitCap = ($maxQaRetries -gt 0 -and $failCount -ge $maxQaRetries)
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
                            break
                        }
                        Write-Host "[$(Get-Date -Format 'HH:mm:ss')] [BlindQA:$sId] PASS ($($qaRes.durationSeconds)s, model=$($qaRes.modelUsed))" -ForegroundColor Green
                    }

                    $step | Add-Member -NotePropertyName "status" -NotePropertyValue "done" -Force
                    $step | Add-Member -NotePropertyName "finishedAt" -NotePropertyValue (Get-Date -Format "o") -Force
                    Save-JsonAtomic -Path $PipelineJsonPath -Object $pipe
                }
            } catch {
                $pipeStatus = "failed"
                $pipeExitCode = 1
                $pipe | Add-Member -NotePropertyName "error" -NotePropertyValue $_.Exception.Message -Force
            }

            Capture-QuotaSnapshot -OutPath $QuotaJsonPath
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
    if (-not $didWork -and (Test-Path $TaskJsonPath)) {
        $task = $null
        try {
            $raw = [System.IO.File]::ReadAllText($TaskJsonPath, [System.Text.Encoding]::UTF8)
            if (-not [string]::IsNullOrWhiteSpace($raw)) { $task = $raw | ConvertFrom-Json }
        } catch {
            Write-Warning "[dispatch] Failed to parse task.json (will retry): $($_.Exception.Message)"
        }

        if ($null -ne $task -and $task.PSObject.Properties["status"] -and $task.status -eq "queued") {
            $didWork = $true
            $rolesCfg = Get-RolesConfig
            $taskId = if ($task.PSObject.Properties["taskId"] -and $task.taskId) { [string]$task.taskId } else { "task-$(Get-Date -Format 'yyyyMMdd-HHmmss')" }
            $taskFileRel = if ($task.PSObject.Properties["taskFile"] -and $task.taskFile) { [string]$task.taskFile } else { "artifacts/dispatch/task.md" }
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

            Write-Host "`n[$(Get-Date -Format 'HH:mm:ss')] Picked up queued task: $taskId (role=$($roleName -replace '^$','none'))" -ForegroundColor Green
            $task | Add-Member -NotePropertyName "status" -NotePropertyValue "running" -Force
            $task | Add-Member -NotePropertyName "startedAt" -NotePropertyValue (Get-Date -Format "o") -Force
            Save-JsonAtomic -Path $TaskJsonPath -Object $task

            Capture-QuotaSnapshot -OutPath $QuotaBeforeJsonPath
            $bRes = Invoke-AgyBuilder -StepId $taskId -ExecProjectPath $execProjectPath -TaskFileRel $taskFileRel -Mode $mode -Effort $effort -Model $model -Timeout $timeout -ExtraAddDirs $extraDirs -OutResultPath $ResultJsonPath -OutStderrPath $StderrLogPath -RoleName $roleName -RoleMeta $roleMeta

            $finalStatus = $bRes.status
            $exitCode = $bRes.exitCode
            $totalSec = $bRes.durationSeconds

            if ($finalStatus -eq "done" -and $task.PSObject.Properties["qa"] -and $null -ne $task.qa) {
                $qaRes = Invoke-IsolatedBlindQa -StepId $taskId -ExecProjectPath $execProjectPath -QaSpec $task.qa -FallbackQaRole $pairedQa -PipelineQaModel "" -DefaultModel $bRes.modelUsed -RolesCfg $rolesCfg
                $totalSec = [math]::Round($totalSec + $qaRes.durationSeconds, 2)
                $task | Add-Member -NotePropertyName "qaVerdict" -NotePropertyValue $qaRes.verdict -Force
                $task | Add-Member -NotePropertyName "qaModel" -NotePropertyValue $qaRes.modelUsed -Force
                $task | Add-Member -NotePropertyName "qaReportFile" -NotePropertyValue "artifacts/dispatch/qa-report-$taskId.json" -Force
                $task | Add-Member -NotePropertyName "qaSummary" -NotePropertyValue $qaRes.summary -Force
                if ($qaRes.verdict -ne "PASS") {
                    $failCount = if ($task.PSObject.Properties["qaFailCount"] -and $null -ne $task.qaFailCount) { [int]$task.qaFailCount + 1 } else { 1 }
                    $task | Add-Member -NotePropertyName "qaFailCount" -NotePropertyValue $failCount -Force
                    $hitCap = ($maxQaRetries -gt 0 -and $failCount -ge $maxQaRetries)
                    $finalStatus = if ($hitCap) { "needs_human" } else { "qa_failed" }
                    $exitCode = if ($hitCap) { 4 } else { 3 }
                }
            }

            Capture-QuotaSnapshot -OutPath $QuotaJsonPath
            $task | Add-Member -NotePropertyName "status" -NotePropertyValue $finalStatus -Force
            $task | Add-Member -NotePropertyName "finishedAt" -NotePropertyValue (Get-Date -Format "o") -Force
            $task | Add-Member -NotePropertyName "exitCode" -NotePropertyValue $exitCode -Force
            $task | Add-Member -NotePropertyName "durationSeconds" -NotePropertyValue $totalSec -Force
            $task | Add-Member -NotePropertyName "builderModel" -NotePropertyValue $bRes.modelUsed -Force
            $task | Add-Member -NotePropertyName "resultFile" -NotePropertyValue "artifacts/dispatch/result.json" -Force
            if ($bRes.error) { $task | Add-Member -NotePropertyName "error" -NotePropertyValue $bRes.error -Force }
            if (Test-Path $QuotaBeforeJsonPath) { $task | Add-Member -NotePropertyName "quotaBeforeFile" -NotePropertyValue "artifacts/dispatch/quota-before.json" -Force }
            if (Test-Path $QuotaJsonPath) { $task | Add-Member -NotePropertyName "quotaFile" -NotePropertyValue "artifacts/dispatch/quota.json" -Force }
            Save-JsonAtomic -Path $TaskJsonPath -Object $task

            $color = if ($finalStatus -eq "done") { "Green" } elseif ($finalStatus -in @("qa_failed", "needs_human", "blocked")) { "Yellow" } else { "Red" }
            Write-Host "[$(Get-Date -Format 'HH:mm:ss')] Finished $taskId -> $finalStatus (exitCode=$exitCode, denied=$($bRes.deniedCount), ${totalSec}s)" -ForegroundColor $color
            if ($Once) { exit $exitCode }
        }
    }

    if ($Once -and -not $didWork) {
        Write-Host "[dispatch] No queued task or pipeline found (-Once exiting)." -ForegroundColor Yellow
        exit 0
    }

    Start-Sleep -Seconds $PollIntervalSeconds
}
