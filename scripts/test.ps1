param([switch]$ApiOnly)

. "$PSScriptRoot/common.ps1"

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
