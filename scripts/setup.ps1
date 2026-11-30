param(
    [switch]$ApiOnly,
    [switch]$WithRuntime
)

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
$bootstrapLock = Join-Path $PSScriptRoot 'python-bootstrap.lock'
Invoke-Checked $ApiPython @('-m', 'pip', 'install', '--require-hashes', '-r', $bootstrapLock)
Invoke-Checked $ApiPython @('-m', 'pip', 'install', '--require-hashes', '-r', (Join-Path $ProjectRoot 'apps/api/requirements.lock'))
if (-not $ApiOnly) {
    Invoke-Checked 'npm.cmd' @('--prefix', (Join-Path $ProjectRoot 'apps/web'), 'ci')
}

if ($WithRuntime) {
    if (-not (Test-Path -LiteralPath $RuntimePython)) {
        Invoke-Checked 'py' @('-3.12', '-m', 'venv', (Join-Path $ProjectRoot '.runtime/tracking'))
    }
    Invoke-Checked $RuntimePython @('-m', 'pip', 'install', '--require-hashes', '-r', $bootstrapLock)
    Invoke-Checked $RuntimePython @('-m', 'pip', 'install', '--require-hashes', '-r', (Join-Path $ProjectRoot 'apps/api/requirements.lock'))
    Invoke-Checked $RuntimePython @('-m', 'pip', 'install', '-r', (Join-Path $ProjectRoot 'live_capture/requirements.txt'))
    Invoke-Checked $RuntimePython @('-m', 'pip', 'check')
    Push-Location $ProjectRoot
    try {
        Invoke-Checked $RuntimePython @('-m', 'ai.download_pose_models')
    } finally {
        Pop-Location
    }
}
