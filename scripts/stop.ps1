. "$PSScriptRoot/common.ps1"

if (Test-Path -LiteralPath $EnvironmentFile) {
    Invoke-ProjectCompose @('stop', 'db')
}
