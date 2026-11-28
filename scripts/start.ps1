param(
    [Parameter(Mandatory)]
    [ValidateSet('db', 'api', 'web')]
    [string]$Service
)

. "$PSScriptRoot/common.ps1"

if (-not (Test-Path -LiteralPath $EnvironmentFile)) {
    throw 'Run scripts/setup.ps1 first.'
}

switch ($Service) {
    'db' {
        $port = Get-ProjectPort 'GYMVISION_DB_PORT' 55432
        $running = Invoke-ProjectCompose @('ps', '--status', 'running', '-q', 'db')
        $options = @('up', '-d', '--wait', '--wait-timeout', '90')
        if (-not $running) {
            Assert-PortAvailable $port
        } else {
            $publishedPort = Invoke-ProjectCompose @('port', 'db', '5432')
            if ($publishedPort -ne "127.0.0.1:$port") {
                throw 'Stop the GymVision database before changing its published port.'
            }
            $options += '--no-recreate'
        }
        Invoke-ProjectCompose ($options + 'db')
    }
    'api' {
        $port = Get-ProjectPort 'GYMVISION_API_PORT' 8765
        Assert-PortAvailable $port
        Push-Location (Join-Path $ProjectRoot 'apps/api')
        try {
            Invoke-Checked $ApiPython @('-m', 'gymvision_api')
        } finally {
            Pop-Location
        }
    }
    'web' {
        $port = Get-ProjectPort 'GYMVISION_WEB_PORT' 4271
        Assert-PortAvailable $port
        Invoke-Checked 'npm.cmd' @('--prefix', (Join-Path $ProjectRoot 'apps/web'), 'start', '--', '--port', "$port")
    }
}
