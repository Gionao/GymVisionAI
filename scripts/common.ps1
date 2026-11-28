$ErrorActionPreference = 'Stop'
$script:ProjectRoot = Split-Path -Parent $PSScriptRoot
$script:EnvironmentFile = Join-Path $ProjectRoot '.env'
$script:ApiPython = Join-Path $ProjectRoot '.venv/Scripts/python.exe'

function Invoke-Checked {
    param([string]$Command, [string[]]$Arguments)
    & $Command @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "$Command failed with exit code $LASTEXITCODE"
    }
}

function Get-ProjectPort {
    param([string]$Name, [int]$Default)
    $value = [Environment]::GetEnvironmentVariable($Name)
    if ($null -eq $value -and (Test-Path -LiteralPath $EnvironmentFile)) {
        $entry = Get-Content -LiteralPath $EnvironmentFile |
            Where-Object { $_ -match "^\s*$Name\s*=" } | Select-Object -Last 1
        if ($entry) {
            $value = (($entry -split '=', 2)[1]).Trim().Trim('"', "'")
        }
    }
    if ($null -eq $value) { return $Default }
    $port = 0
    if (-not [int]::TryParse($value, [ref]$port) -or $port -lt 1 -or $port -gt 65535) {
        throw "$Name must be a port between 1 and 65535"
    }
    return $port
}

function Assert-PortAvailable {
    param([int]$Port)
    $listener = [Net.Sockets.TcpListener]::new([Net.IPAddress]::Loopback, $Port)
    $listener.ExclusiveAddressUse = $true
    try {
        $listener.Start()
    } catch {
        throw "Local port $Port is unavailable. Select another port in .env."
    } finally {
        $listener.Stop()
    }
}

function Invoke-ProjectCompose {
    param([string[]]$Arguments)
    $composeFile = Join-Path $ProjectRoot 'docker-compose.yml'
    $options = @('compose', '--project-name', 'gymvision-ai', '--env-file', $EnvironmentFile, '-f', $composeFile)
    Invoke-Checked 'docker' ($options + $Arguments)
}
