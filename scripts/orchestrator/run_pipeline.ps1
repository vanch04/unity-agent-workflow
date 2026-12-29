<#
.SYNOPSIS
    Unity Agent Workflow v4.7 -- Unified Multi-Mode Launcher (Status | CLI | Watch | Intake | Batch).

.DESCRIPTION
    Single entry point for running, inspecting, or handing off the EXACT same `artifacts/dispatch/pipeline.json`
    and multi-map `artifacts/dispatch/batch-queue.json`:
      - `-Mode status` : Validate `pipeline.json` (roles + DAG cycles/dependsOn) and print CLI + AGY UI commands.
      - `-Mode cli`    : Run one shot of `runners/watch_dispatch.ps1 -Once` (persistent 6-layer Blind QA Sandbox).
      - `-Mode watch`  : Start continuous `runners/watch_dispatch.ps1` watcher loop.
      - `-Mode intake` : Scan `<project>/inbox/*` via `intake_map_folder.py --all --update-queue` (0 tokens).
      - `-Mode batch`  : Run `batch_runner.py` across `inbox/` + `batch-queue.json` with quota breaker & fault isolation.
#>
[CmdletBinding()]
param(
    [ValidateSet("status", "cli", "watch", "intake", "batch")]
    [string]$Mode = "status",
    [string]$ProjectPath = "",
    [string]$PipelinePath = "",
    [switch]$AllowAllTools,
    [switch]$CleanQaSandbox,
    [switch]$Sequential
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$OrchestratorRoot = $PSScriptRoot
$KitRoot = (Resolve-Path (Join-Path $OrchestratorRoot "..\..")).Path
if ([string]::IsNullOrWhiteSpace($ProjectPath)) {
    $ProjectPath = $KitRoot
} else {
    $ProjectPath = (Resolve-Path $ProjectPath).Path
}

if ([string]::IsNullOrWhiteSpace($PipelinePath)) {
    $PipelinePath = Join-Path $ProjectPath "artifacts\dispatch\pipeline.json"
} elseif (-not [System.IO.Path]::IsPathRooted($PipelinePath)) {
    $PipelinePath = Join-Path $ProjectPath $PipelinePath
}

$RolesPath = Join-Path $OrchestratorRoot "config\roles.json"
$WatcherPath = Join-Path $OrchestratorRoot "runners\watch_dispatch.ps1"
$ParallelCliPath = Join-Path $OrchestratorRoot "runners\parallel_cli_runner.py"
$UiWorkflowPath = (Join-Path $OrchestratorRoot "runners\u3d_stage_qa_workflow.py").Replace("\", "/")
$DagScript = Join-Path $OrchestratorRoot "dag_scheduler.py"
$IntakeScript = Join-Path $KitRoot "scripts\python\intake_map_folder.py"
$BatchScript = Join-Path $OrchestratorRoot "batch_runner.py"

function Find-RealPython {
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
    foreach ($bpy in @(Get-ChildItem -Path "C:\Program Files\Blender Foundation\Blender *\*\python\bin\python.exe" -File -ErrorAction SilentlyContinue | Sort-Object FullName -Descending)) {
        if (-not $fallback.Contains($bpy.FullName)) { $fallback.Add($bpy.FullName) }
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
    return "python"
}

function Show-PipelineStatus {
    param([string]$PipeFile)
    if (-not (Test-Path -LiteralPath $PipeFile)) {
        Write-Host "No pipeline.json found at: $PipeFile" -ForegroundColor Yellow
        Write-Host "Copy docs\templates\pipeline.template.json -> $PipeFile OR drop map folders into inbox/ and run -Mode intake." -ForegroundColor DarkGray
        return
    }
    $pipe = [System.IO.File]::ReadAllText($PipeFile, [System.Text.Encoding]::UTF8) | ConvertFrom-Json
    $rolesCfg = if (Test-Path -LiteralPath $RolesPath) {
        [System.IO.File]::ReadAllText($RolesPath, [System.Text.Encoding]::UTF8) | ConvertFrom-Json
    } else { $null }

    Write-Host "============================================================" -ForegroundColor DarkCyan
    Write-Host " Shared Pipeline v4.7 (UI + CLI + DAG) : $($pipe.pipelineId)" -ForegroundColor Cyan
    Write-Host " File   : $PipeFile"
    Write-Host " Status : $($pipe.status)"
    Write-Host "------------------------------------------------------------" -ForegroundColor DarkCyan
    $badRoles = 0
    foreach ($s in $pipe.steps) {
        $st = if ($s.PSObject.Properties["status"] -and $s.status) { [string]$s.status } else { "queued" }
        $rl = if ($s.PSObject.Properties["role"] -and $s.role) { [string]$s.role } else { "-" }
        $qaV = if ($s.PSObject.Properties["qaVerdict"] -and $s.qaVerdict) { [string]$s.qaVerdict } else { "-" }
        $fc = if ($s.PSObject.Properties["qaFailCount"] -and $null -ne $s.qaFailCount) { [int]$s.qaFailCount } else { 0 }
        $lk = if ($s.PSObject.Properties["resourceLock"] -and $s.resourceLock) { [string]$s.resourceLock } elseif ($null -ne $rolesCfg -and $rolesCfg.roles.PSObject.Properties[$rl] -and $rolesCfg.roles.$rl.PSObject.Properties["resourceLock"]) { [string]$rolesCfg.roles.$rl.resourceLock } else { "unity" }
        $roleOk = ($null -eq $rolesCfg -or $rl -eq "-" -or $rolesCfg.roles.PSObject.Properties[$rl])
        if (-not $roleOk) { $badRoles++ }
        $flag = if ($roleOk) { "OK" } else { "UNKNOWN_ROLE" }
        Write-Host ("  [{0,-14}] {1,-28} role={2,-18} lock={3,-5} qa={4,-4} fails={5} ({6})" -f $st, $s.stepId, $rl, $lk, $qaV, $fc, $flag)
    }

    $pyExe = Find-RealPython
    if (Test-Path -LiteralPath $DagScript) {
        & $pyExe -B $DagScript --validate $PipeFile | Out-Null
        if ($LASTEXITCODE -ne 0) {
            Write-Host "  [DAG INVALID] Cycle or missing dependsOn detected in $PipeFile" -ForegroundColor Red
            exit 2
        }
        Write-Host "  DAG Validation: PASS (acyclic, all dependsOn resolved)" -ForegroundColor Green
    }

    Write-Host "------------------------------------------------------------" -ForegroundColor DarkCyan
    $pipePosix = (Resolve-Path -LiteralPath $PipeFile).Path.Replace("\", "/")
    Write-Host " Run in CLI (In-project 6-layer isolated Blind QA Sandbox):" -ForegroundColor Green
    Write-Host "   powershell -ExecutionPolicy Bypass -File `"$OrchestratorRoot\run_pipeline.ps1`" -Mode cli -ProjectPath `"$ProjectPath`" -AllowAllTools"
    Write-Host " Run Multi-Map Batch (inbox/<mapId>/ -> auto-plan -> DAG -> batch-queue.json):" -ForegroundColor Green
    Write-Host "   powershell -ExecutionPolicy Bypass -File `"$OrchestratorRoot\run_pipeline.ps1`" -Mode batch -ProjectPath `"$ProjectPath`" -AllowAllTools"
    Write-Host " Run in AGY UI (native run_workflow, zero watcher):" -ForegroundColor Green
    Write-Host "   run_workflow(ScriptPath=`"$UiWorkflowPath`", Args={`"pipelinePath`": `"$pipePosix`"})"
    Write-Host "============================================================" -ForegroundColor DarkCyan
    if ($badRoles -gt 0) { exit 1 }
}

if ($Mode -eq "status") {
    Show-PipelineStatus -PipeFile $PipelinePath
    exit 0
}

if ($Mode -eq "intake") {
    $pyExe = Find-RealPython
    & $pyExe -B $IntakeScript --project $ProjectPath --all --update-queue
    exit $LASTEXITCODE
}

if ($Mode -eq "batch") {
    $pyExe = Find-RealPython
    $bArgs = @("-B", $BatchScript, "--project", $ProjectPath)
    if ($AllowAllTools) { $bArgs += "--allow-all-tools" }
    & $pyExe @bArgs
    exit $LASTEXITCODE
}

if ($Mode -eq "cli" -and -not $Sequential -and (Test-Path -LiteralPath $ParallelCliPath) -and (Test-Path -LiteralPath $PipelinePath)) {
    $pyExe = Find-RealPython
    $pArgs = @("-B", $ParallelCliPath, "--project", $ProjectPath, "--pipeline", $PipelinePath)
    if ($AllowAllTools) { $pArgs += "--allow-all-tools" }
    if ($CleanQaSandbox) { $pArgs += "--clean-qa-sandbox" }
    & $pyExe @pArgs
    exit $LASTEXITCODE
}

$watchArgs = @("-NoLogo", "-ExecutionPolicy", "Bypass", "-File", $WatcherPath, "-ProjectPath", $ProjectPath)
if (-not [string]::IsNullOrWhiteSpace($PipelinePath)) { $watchArgs += @("-PipelinePath", $PipelinePath) }
if ($AllowAllTools) { $watchArgs += "-AllowAllTools" }
if ($CleanQaSandbox) { $watchArgs += "-CleanQaSandbox" }
if ($Mode -eq "cli") { $watchArgs += "-Once" }

& powershell @watchArgs
exit $LASTEXITCODE
