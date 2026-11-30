$ErrorActionPreference = 'Stop'
$script:ProjectRoot = Split-Path -Parent $PSScriptRoot
$script:EnvironmentFile = Join-Path $ProjectRoot '.env'
$script:ApiPython = Join-Path $ProjectRoot '.venv/Scripts/python.exe'
$script:RuntimePython = Join-Path $ProjectRoot '.runtime/tracking/Scripts/python.exe'

function Invoke-Checked {
    param([string]$Command, [string[]]$Arguments)
    & $Command @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "$Command failed with exit code $LASTEXITCODE"
    }
}

function Get-ProjectPort {
    param([string]$Name)
    Push-Location (Join-Path $ProjectRoot 'apps/api')
    try {
        $port = Invoke-Checked $ApiPython @('-m', 'gymvision_api.settings', $Name)
        return [int]$port
    } finally {
        Pop-Location
    }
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

function Get-LocalDockerOptions {
    if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
        throw 'Docker CLI is unavailable on PATH.'
    }
    if ($env:DOCKER_HOST -and -not $env:DOCKER_CONTEXT) {
        $endpoint = $env:DOCKER_HOST
        $options = @('--host', $endpoint)
    } else {
        $context = Invoke-Checked 'docker' @('context', 'show')
        $endpoint = Invoke-Checked 'docker' @('context', 'inspect', '--format', '{{.Endpoints.docker.Host}}', $context)
        $options = @('--context', $context)
    }
    if ($endpoint -notmatch '^npipe:////\./pipe/[^/\\]+$') {
        throw 'GymVision requires a local Windows Docker endpoint (named pipe).'
    }
    return $options
}

function Invoke-ProjectCompose {
    param([string[]]$DockerOptions, [string[]]$Arguments)
    $composeFile = Join-Path $ProjectRoot 'docker-compose.yml'
    $options = @('compose', '--project-name', 'gymvision-ai', '--env-file', $EnvironmentFile, '-f', $composeFile)
    Invoke-Checked 'docker' ($DockerOptions + $options + $Arguments)
}
