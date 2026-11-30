param(
    [ValidateRange(2, 250)][int]$Iterations = 15,
    [ValidateRange(1, 50)][int]$Warmup = 3
)

. "$PSScriptRoot/common.ps1"

if (-not (Test-Path -LiteralPath $RuntimePython)) {
    throw 'Run scripts/setup.ps1 -WithRuntime before benchmarking.'
}

$stamp = (Get-Date).ToUniversalTime().ToString('yyyyMMddTHHmmssZ')
$suffix = [Guid]::NewGuid().ToString('N').Substring(0, 8)
$experiment = "synthetic-$stamp-$suffix"
$output = Join-Path $ProjectRoot ".runtime/benchmarks/$experiment"
New-Item -ItemType Directory -Path $output | Out-Null

Push-Location $ProjectRoot
try {
    $shared = @('--experiment', $experiment, '--iterations', "$Iterations", '--warmup', "$Warmup")
    foreach ($variant in @('lite', 'full')) {
        Invoke-Checked $RuntimePython (@('-m', 'ai.scientific_benchmark', "mediapipe-pose-$variant",
            '--model-file', ".runtime/pose-models/pose_landmarker_$variant.task",
            '--output', (Join-Path $output "pose-$variant.json")) + $shared)
    }
    Invoke-Checked $RuntimePython (@('-m', 'ai.scientific_benchmark', 'mediapipe-holistic-legacy',
        '--profile', 'high_detail', '--output', (Join-Path $output 'holistic.json')) + $shared)
    Write-Output $output
} finally {
    Pop-Location
}
