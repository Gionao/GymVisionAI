param(
    [switch]$ApiOnly,
    [switch]$Integration
)

. "$PSScriptRoot/common.ps1"

if ($Integration) {
    if ($ApiOnly) { throw 'Use either -ApiOnly or -Integration.' }
    & "$PSScriptRoot/test-integration.ps1"
    return
}

Push-Location (Join-Path $ProjectRoot 'apps/api')
try {
    Invoke-Checked $ApiPython @('-m', 'pytest', '-q')
} finally {
    Pop-Location
}
if (-not $ApiOnly) {
    & (Join-Path $ProjectRoot 'tests/powershell/docker.ps1')
    Invoke-Checked 'npm.cmd' @('--prefix', (Join-Path $ProjectRoot 'apps/web'), 'test')
    Invoke-Checked 'npm.cmd' @('--prefix', (Join-Path $ProjectRoot 'apps/web'), 'run', 'build')
}
