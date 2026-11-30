param(
    [Parameter(Mandatory)]
    [ValidateSet('db', 'api', 'worker', 'web')]
    [string]$Service
)

. "$PSScriptRoot/common.ps1"

if (-not (Test-Path -LiteralPath $EnvironmentFile)) {
    throw 'Run scripts/setup.ps1 first.'
}

switch ($Service) {
    'db' {
        $DockerOptions = Get-LocalDockerOptions
        $resolved = ((Invoke-ProjectCompose $DockerOptions @('config', '--format', 'json')) -join "`n") | ConvertFrom-Json
        $ports = @($resolved.services.db.ports)
        $port = 0
        if ($ports.Count -ne 1 -or $ports[0].host_ip -ne '127.0.0.1' -or
            -not [int]::TryParse($ports[0].published, [ref]$port) -or $port -lt 1 -or $port -gt 65535) {
            throw 'PostgreSQL must publish exactly one loopback port between 1 and 65535.'
        }
        $running = Invoke-ProjectCompose $DockerOptions @('ps', '--status', 'running', '-q', 'db')
        $options = @('up', '-d', '--wait', '--wait-timeout', '90')
        if (-not $running) {
            Assert-PortAvailable $port
        } else {
            $publishedPort = Invoke-ProjectCompose $DockerOptions @('port', 'db', '5432')
            if ($publishedPort -ne "127.0.0.1:$port") {
                throw 'Stop the GymVision database before changing its published port.'
            }
            $options += '--no-recreate'
        }
        Invoke-ProjectCompose $DockerOptions ($options + 'db')
    }
    'api' {
        $port = Get-ProjectPort 'GYMVISION_API_PORT'
        Assert-PortAvailable $port
        Push-Location (Join-Path $ProjectRoot 'apps/api')
        try {
            Invoke-Checked $ApiPython @('-m', 'gymvision_api', '--port', "$port")
        } finally {
            Pop-Location
        }
    }
    'worker' {
        Push-Location (Join-Path $ProjectRoot 'apps/api')
        try {
            Invoke-Checked $ApiPython @('-m', 'gymvision_api.worker')
        } finally {
            Pop-Location
        }
    }
    'web' {
        $port = Get-ProjectPort 'GYMVISION_WEB_PORT'
        Assert-PortAvailable $port
        $previousApiPort = $env:GYMVISION_API_PORT
        $env:GYMVISION_API_PORT = Get-ProjectPort 'GYMVISION_API_PORT'
        try {
            Invoke-Checked 'npm.cmd' @('--prefix', (Join-Path $ProjectRoot 'apps/web'), 'start', '--', '--port', "$port")
        } finally {
            $env:GYMVISION_API_PORT = $previousApiPort
        }
    }
}
