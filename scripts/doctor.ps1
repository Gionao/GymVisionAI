$ErrorActionPreference = 'Continue'

$checks = [ordered]@{
    git = @('--version')
    gh = @('--version')
    py = @('-3.12', '--version')
    node = @('--version')
    'npm.cmd' = @('--version')
    docker = @('--version')
    ffmpeg = @('-version')
    'nvidia-smi' = @('--query-gpu=name,driver_version,memory.total', '--format=csv')
}

Write-Output ("PowerShell " + $PSVersionTable.PSVersion)
foreach ($tool in $checks.Keys) {
    if (-not (Get-Command $tool -ErrorAction SilentlyContinue)) {
        Write-Warning "$tool is unavailable on PATH."
        continue
    }
    try {
        $arguments = $checks[$tool]
        $output = & $tool @arguments 2>&1
        if ($LASTEXITCODE -ne 0) {
            Write-Warning "$tool exited with code $LASTEXITCODE."
            $output | Select-Object -First 1
        } elseif ($tool -eq 'nvidia-smi') {
            $output
        } else {
            $output | Select-Object -First 1
        }
    } catch {
        Write-Warning "$tool could not be started."
    }
}
if (Get-Command docker -ErrorAction SilentlyContinue) {
    . "$PSScriptRoot/common.ps1"
    try {
        $dockerOptions = Get-LocalDockerOptions
        Invoke-Checked 'docker' ($dockerOptions + @('compose', 'version'))
        Invoke-Checked 'docker' ($dockerOptions + @('info', '--format', '{{.ServerVersion}}'))
    } catch {
        Write-Warning $_.Exception.Message
    }
}
