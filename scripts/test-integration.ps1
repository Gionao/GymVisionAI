param(
    [ValidateRange(1, 65535)][int]$DbPort = 55479,
    [ValidateRange(1, 65535)][int]$ApiPort = 18765,
    [ValidateRange(1, 65535)][int]$WebPort = 14271,
    [ValidateRange(1, 65535)][int]$LivePort = 18016,
    [ValidateSet('msedge', 'chrome', 'chromium')][string]$Browser = 'msedge'
)

. "$PSScriptRoot/common.ps1"

if (-not (Test-Path -LiteralPath $RuntimePython)) {
    throw 'Run scripts/setup.ps1 -WithRuntime before integration tests.'
}
$dockerOptions = Get-LocalDockerOptions
$ports = @($DbPort, $ApiPort, $WebPort, $LivePort)
if (($ports | Select-Object -Unique).Count -ne $ports.Count) {
    throw 'Integration ports must be distinct.'
}
foreach ($port in $ports) { Assert-PortAvailable $port }

$runId = [Guid]::NewGuid().ToString('N')
$output = Join-Path $ProjectRoot ".runtime/integration/$runId"
New-Item -ItemType Directory -Path $output -Force | Out-Null
$compose = $dockerOptions + @('compose', '--project-name', "gymvision-test-$runId",
    '--env-file', (Join-Path $ProjectRoot '.env.example'),
    '-f', (Join-Path $ProjectRoot 'docker-compose.yml'))
$variables = @{
    PYTHONPATH = "$(Join-Path $ProjectRoot 'apps/api');$ProjectRoot"
    GYMVISION_POSE_PYTHON = $RuntimePython
    GYMVISION_POSE_MODELS = Join-Path $ProjectRoot '.runtime/pose-models'
    GYMVISION_MAX_UPLOAD_BYTES = '536870912'
    GYMVISION_FFPROBE = 'ffprobe'
    GYMVISION_DB_PASSWORD = [Guid]::NewGuid().ToString('N')
    GYMVISION_DB_PORT = "$DbPort"
    GYMVISION_API_PORT = "$ApiPort"
    GYMVISION_WEB_PORT = "$WebPort"
    GYMVISION_LIVE_PORT = "$LivePort"
    GYMVISION_STORAGE = Join-Path $output 'storage'
    GYMVISION_POSTGRES_TESTS = '1'
    GYMVISION_BROWSER_CHANNEL = if ($Browser -eq 'chromium') { '' } else { $Browser }
}
$previous = @{}
$services = @()
$composeStarted = $false

function Wait-LocalHttp([string]$Url) {
    for ($attempt = 0; $attempt -lt 30; $attempt++) {
        try {
            if ((Invoke-WebRequest -Uri $Url -UseBasicParsing -TimeoutSec 2).StatusCode -eq 200) { return }
        } catch {
            Start-Sleep -Milliseconds 500
        }
    }
    throw "Integration service did not become ready at $Url. Logs: $output"
}

Push-Location $ProjectRoot
try {
    foreach ($key in $variables.Keys) {
        $previous[$key] = [Environment]::GetEnvironmentVariable($key, 'Process')
        [Environment]::SetEnvironmentVariable($key, $variables[$key], 'Process')
    }
    Invoke-Checked 'docker' ($compose + @('config', '--quiet'))
    $composeStarted = $true
    Invoke-Checked 'docker' ($compose + @('up', '-d', '--wait', '--wait-timeout', '90', 'db'))
    Invoke-Checked $RuntimePython @('-m', 'alembic', '-c', 'apps/api/alembic.ini', 'upgrade', 'head')
    Invoke-Checked $RuntimePython @('-m', 'alembic', '-c', 'apps/api/alembic.ini', 'downgrade', 'base')
    Invoke-Checked $RuntimePython @('-m', 'alembic', '-c', 'apps/api/alembic.ini', 'upgrade', 'head')
    Invoke-Checked $RuntimePython @('-m', 'alembic', '-c', 'apps/api/alembic.ini', 'upgrade', 'head')
    $services += Start-Process $RuntimePython -ArgumentList @('-m', 'gymvision_api') -WindowStyle Hidden -PassThru `
        -RedirectStandardOutput (Join-Path $output 'api.out.log') -RedirectStandardError (Join-Path $output 'api.err.log')
    $services += Start-Process $RuntimePython -ArgumentList @('-m', 'live_capture', '--port', "$LivePort") -WindowStyle Hidden -PassThru `
        -RedirectStandardOutput (Join-Path $output 'live.out.log') -RedirectStandardError (Join-Path $output 'live.err.log')
    Wait-LocalHttp "http://127.0.0.1:$ApiPort/api/v1/health"
    Wait-LocalHttp "http://127.0.0.1:$LivePort/status"
    Invoke-Checked 'npm.cmd' @('--prefix', 'apps/web', 'run', 'e2e')

    # Existing TestClient fixtures check the standard allowed origin, without binding a real listener.
    $env:GYMVISION_API_PORT = '8765'
    $env:GYMVISION_WEB_PORT = '4271'
    Invoke-Checked $RuntimePython @('-m', 'pytest', '-q', 'ai', 'video_processing', 'pose_tracking', 'apps/api/tests', 'live_capture')
} finally {
    try {
        foreach ($service in $services) {
            if (-not $service.HasExited) { Stop-Process -InputObject $service -ErrorAction SilentlyContinue }
        }
        if ($composeStarted) { Invoke-Checked 'docker' ($compose + @('down', '--volumes')) }
    } finally {
        foreach ($key in $previous.Keys) {
            [Environment]::SetEnvironmentVariable($key, $previous[$key], 'Process')
        }
        Pop-Location
    }
}
