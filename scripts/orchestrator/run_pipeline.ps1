<#
.SYNOPSIS
    Unity Agent Workflow v4.4 -- Unified Dual-Mode Launcher (CLI + AGY UI sharing 100% the same pipeline.json).

.DESCRIPTION
    Single entry point for running, inspecting, or handing off the EXACT same `artifacts/dispatch/pipeline.json`:
      - `-Mode status` : Validate `pipeline.json` against `config/roles.json`, show per-step state, and print
                         both the CLI command AND the exact AGY UI `run_workflow` call to resume it.
      - `-Mode cli`    : Run one shot of `runners/watch_dispatch.ps1 -Once` (persistent in-project Blind QA Sandbox).
      - `-Mode watch`  : Start continuous `runners/watch_dispatch.ps1` watcher loop.

.EXAMPLE
    .\scripts\orchestrator\run_pipeline.ps1 -Mode status -ProjectPath .
    .\scripts\orchestrator\run_pipeline.ps1 -Mode cli -ProjectPath . -AllowAllTools
    .\scripts\orchestrator\run_pipeline.ps1 -Mode watch -ProjectPath "samples\jx3d-urp-sample" -AllowAllTools
#>
[CmdletBinding()]
param(
    [ValidateSet("status", "cli", "watch")]
    [string]$Mode = "status",
    [string]$ProjectPath = "",
    [string]$PipelinePath = "",
    [switch]$AllowAllTools,
    [switch]$CleanQaSandbox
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
$UiWorkflowPath = (Join-Path $OrchestratorRoot "runners\u3d_stage_qa_workflow.py").Replace("\", "/")

function Show-PipelineStatus {
    param([string]$PipeFile)
    if (-not (Test-Path -LiteralPath $PipeFile)) {
        Write-Host "No pipeline.json found at: $PipeFile" -ForegroundColor Yellow
        Write-Host "Copy docs\templates\pipeline.template.json -> $PipeFile to start." -ForegroundColor DarkGray
        return
    }
    $pipe = [System.IO.File]::ReadAllText($PipeFile, [System.Text.Encoding]::UTF8) | ConvertFrom-Json
    $rolesCfg = if (Test-Path -LiteralPath $RolesPath) {
        [System.IO.File]::ReadAllText($RolesPath, [System.Text.Encoding]::UTF8) | ConvertFrom-Json
    } else { $null }

    Write-Host "============================================================" -ForegroundColor DarkCyan
    Write-Host " Shared Pipeline v4.4 (100% UI + CLI) : $($pipe.pipelineId)" -ForegroundColor Cyan
    Write-Host " File   : $PipeFile"
    Write-Host " Status : $($pipe.status)"
    Write-Host "------------------------------------------------------------" -ForegroundColor DarkCyan
    $badRoles = 0
    foreach ($s in $pipe.steps) {
        $st = if ($s.PSObject.Properties["status"] -and $s.status) { [string]$s.status } else { "queued" }
        $rl = if ($s.PSObject.Properties["role"] -and $s.role) { [string]$s.role } else { "-" }
        $qaV = if ($s.PSObject.Properties["qaVerdict"] -and $s.qaVerdict) { [string]$s.qaVerdict } else { "-" }
        $fc = if ($s.PSObject.Properties["qaFailCount"] -and $null -ne $s.qaFailCount) { [int]$s.qaFailCount } else { 0 }
        $roleOk = ($null -eq $rolesCfg -or $rl -eq "-" -or $rolesCfg.roles.PSObject.Properties[$rl])
        if (-not $roleOk) { $badRoles++ }
        $flag = if ($roleOk) { "OK" } else { "UNKNOWN_ROLE" }
        Write-Host ("  [{0,-11}] {1,-26} role={2,-15} qa={3,-4} fails={4} ({5})" -f $st, $s.stepId, $rl, $qaV, $fc, $flag)
    }
    Write-Host "------------------------------------------------------------" -ForegroundColor DarkCyan
    $pipePosix = (Resolve-Path -LiteralPath $PipeFile).Path.Replace("\", "/")
    Write-Host " Run in CLI (In-project 6-layer isolated Blind QA Sandbox):" -ForegroundColor Green
    Write-Host "   powershell -ExecutionPolicy Bypass -File `"$OrchestratorRoot\run_pipeline.ps1`" -Mode cli -ProjectPath `"$ProjectPath`" -AllowAllTools"
    Write-Host " Run in AGY UI (native run_workflow, zero watcher):" -ForegroundColor Green
    Write-Host "   run_workflow(ScriptPath=`"$UiWorkflowPath`", Args={`"pipelinePath`": `"$pipePosix`"})"
    Write-Host "============================================================" -ForegroundColor DarkCyan
    if ($badRoles -gt 0) { exit 1 }
}

if ($Mode -eq "status") {
    Show-PipelineStatus -PipeFile $PipelinePath
    exit 0
}

$watchArgs = @("-NoLogo", "-ExecutionPolicy", "Bypass", "-File", $WatcherPath, "-ProjectPath", $ProjectPath)
if ($AllowAllTools) { $watchArgs += "-AllowAllTools" }
if ($CleanQaSandbox) { $watchArgs += "-CleanQaSandbox" }
if ($Mode -eq "cli") { $watchArgs += "-Once" }

& powershell @watchArgs
exit $LASTEXITCODE
