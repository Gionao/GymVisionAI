param([switch]$ApiOnly)

. "$PSScriptRoot/common.ps1"

if (-not (Test-Path -LiteralPath $EnvironmentFile)) {
    $bytes = New-Object byte[] 32
    $rng = [Security.Cryptography.RandomNumberGenerator]::Create()
    try {
        $rng.GetBytes($bytes)
    } finally {
        $rng.Dispose()
    }
    $password = [BitConverter]::ToString($bytes).Replace('-', '')
    $template = Get-Content -Raw -LiteralPath (Join-Path $ProjectRoot '.env.example')
    $configuration = $template -replace '(?m)^GYMVISION_DB_PASSWORD=', "GYMVISION_DB_PASSWORD=$password"
    New-Item -ItemType File -Path $EnvironmentFile -Value $configuration | Out-Null
}

if (-not (Test-Path -LiteralPath $ApiPython)) {
    Invoke-Checked 'py' @('-3.12', '-m', 'venv', (Join-Path $ProjectRoot '.venv'))
}
Invoke-Checked $ApiPython @('-m', 'pip', 'install', '--require-hashes', '-r', (Join-Path $ProjectRoot 'apps/api/requirements.lock'))
if (-not $ApiOnly) {
    Invoke-Checked 'npm.cmd' @('--prefix', (Join-Path $ProjectRoot 'apps/web'), 'ci')
}
