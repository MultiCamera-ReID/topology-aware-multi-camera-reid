<#
.SYNOPSIS
Setup, verify, or tear down the disposable Phase 4 isolated Docker environment.
Never touches the default project, existing development database, or unrelated containers.
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [ValidateSet("check", "up", "up-api", "status", "down")]
    [string]$Action,
    [string]$ProjectName = "scout-epoch5-phase4",
    [string]$ComposeFile = "configs/experiments/compose.epoch5_phase4.yml"
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

# Safety guards: refuse production/default names or ports.
if ($ProjectName -eq "topology-aware-reid-epoch5" -or $ProjectName -eq "topology-aware-multi-camera-reid") {
    throw "Refusing to operate on non-isolated project name: $ProjectName"
}

$EnvDir = "artifacts/epoch5_phase4"
New-Item -ItemType Directory -Force -Path $EnvDir, "$EnvDir/media_base", "$EnvDir/media_epoch5" | Out-Null

function Test-DockerEngine {
    $prev = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        $null = & docker version 2>$null
        return ($LASTEXITCODE -eq 0)
    } finally {
        $ErrorActionPreference = $prev
    }
}

switch ($Action) {
    "check" {
        $os = Get-CimInstance Win32_OperatingSystem
        $freeRamGb = [math]::Round($os.FreePhysicalMemory / 1MB, 2)
        $freeDiskD = [math]::Round((Get-PSDrive D).Free / 1GB, 2)
        $dockerOk = Test-DockerEngine
        $ports = @(15432, 18000, 18001)
        $inUse = @()
        foreach ($p in $ports) {
            if (Get-NetTCPConnection -State Listen -LocalPort $p -ErrorAction SilentlyContinue) {
                $inUse += $p
            }
        }
        [pscustomobject]@{
            ProjectName = $ProjectName
            ComposeFile = $ComposeFile
            DockerEngineRunning = $dockerOk
            FreeRamGB = $freeRamGb
            FreeDiskD_GB = $freeDiskD
            IsolatedPortsInUse = ($inUse -join ",")
            ReadyForDocker = ($dockerOk -and $freeRamGb -ge 2.5 -and $freeDiskD -ge 2.0 -and $inUse.Count -eq 0)
        } | Format-List
    }
    "up" {
        if (-not (Test-DockerEngine)) {
            throw "Docker engine is not running. Start Docker Desktop manually and retry."
        }
        & docker compose -p $ProjectName -f $ComposeFile up -d postgres
        if ($LASTEXITCODE -ne 0) { throw "docker compose up failed" }
    }
    "up-api" {
        if (-not (Test-DockerEngine)) {
            throw "Docker engine is not running. Start Docker Desktop manually and retry."
        }
        & docker compose -p $ProjectName -f $ComposeFile --profile api up -d --build
        if ($LASTEXITCODE -ne 0) { throw "docker compose up-api failed" }
    }
    "status" {
        if (-not (Test-DockerEngine)) {
            Write-Warning "Docker engine is not running."
            return
        }
        & docker compose -p $ProjectName -f $ComposeFile ps
    }
    "down" {
        if (-not (Test-DockerEngine)) {
            Write-Warning "Docker engine is not running; nothing to stop."
            return
        }
        & docker compose -p $ProjectName -f $ComposeFile down -v --remove-orphans
        if ($LASTEXITCODE -ne 0) { throw "docker compose down failed" }
    }
}
