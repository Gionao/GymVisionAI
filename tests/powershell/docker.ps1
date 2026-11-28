$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$start = Join-Path $root 'scripts/start.ps1'
$stop = Join-Path $root 'scripts/stop.ps1'

function Assert-Throws {
    param([scriptblock]$Action, [string]$Message)
    try {
        & $Action
    } catch {
        if ($_.Exception.Message -like "*$Message*") { return }
        throw
    }
    throw "Expected error: $Message"
}

$dockerState = @{
    Calls = [Collections.Generic.List[string]]::new()
    Endpoint = 'npipe:////./pipe/docker_engine'
    Running = $false
    PublishedPort = 0
    ReportedPort = 0
}

# Replace the CLI for this test process. No Docker daemon is contacted.
function docker {
    $command = $args -join ' '
    $dockerState.Calls.Add($command)
    $global:LASTEXITCODE = 0
    switch -Wildcard ($command) {
        'context show' { 'test-context' }
        'context inspect *' { $dockerState.Endpoint }
        '* config --format json' {
            '{"services":{"db":{"ports":[{"host_ip":"127.0.0.1","published":"' +
                $dockerState.PublishedPort + '"}]}}}'
        }
        '* ps --status running -q db' { if ($dockerState.Running) { 'test-container' } }
        '* port db 5432' { "127.0.0.1:$($dockerState.ReportedPort)" }
        '* up -d * db' {}
        '* stop db' {}
        default { throw "Unexpected Docker command: $command" }
    }
}

$previousHost = $env:DOCKER_HOST
$previousContext = $env:DOCKER_CONTEXT
try {
    $env:DOCKER_HOST = 'tcp://192.0.2.1:2375'
    $env:DOCKER_CONTEXT = $null
    Assert-Throws { & $start -Service db } 'local Windows Docker endpoint'
    if ($dockerState.Calls.Count -ne 0) { throw 'Remote Docker host was used.' }

    $env:DOCKER_HOST = $null
    $dockerState.Endpoint = 'ssh://remote.invalid'
    Assert-Throws { & $stop } 'local Windows Docker endpoint'
    if ($dockerState.Calls -match ' compose ') { throw 'Remote Docker context was used.' }

    $dockerState.Endpoint = 'npipe:////./pipe/docker_engine'
    $listener = [Net.Sockets.TcpListener]::new([Net.IPAddress]::Loopback, 0)
    $listener.ExclusiveAddressUse = $true
    $listener.Start()
    try {
        $dockerState.PublishedPort = $listener.LocalEndpoint.Port
        Assert-Throws { & $start -Service db } 'is unavailable'
        if ($dockerState.Calls -match ' up -d ') { throw 'Compose up ran on an occupied port.' }
    } finally {
        $listener.Stop()
    }

    $dockerState.Running = $true
    $dockerState.ReportedPort = $dockerState.PublishedPort + 1
    Assert-Throws { & $start -Service db } 'before changing its published port'
    $dockerState.ReportedPort = $dockerState.PublishedPort
    & $start -Service db
    if (-not ($dockerState.Calls -match ' --no-recreate db$')) { throw 'Running DB may be recreated.' }

    & $stop
    if ($dockerState.Calls[-1] -notmatch '^--context test-context compose --project-name gymvision-ai .+ stop db$') {
        throw 'Stop was not scoped to the GymVision db service.'
    }
    'PowerShell Docker regression checks passed.'
} finally {
    $env:DOCKER_HOST = $previousHost
    $env:DOCKER_CONTEXT = $previousContext
}
