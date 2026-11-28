. "$PSScriptRoot/common.ps1"

if (-not (Test-Path -LiteralPath $EnvironmentFile)) {
    throw 'Restore the GymVision .env before stopping the database.'
}
$DockerOptions = Get-LocalDockerOptions
Invoke-ProjectCompose $DockerOptions @('stop', 'db')
