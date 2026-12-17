$ErrorActionPreference = 'Stop'
$project = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
Push-Location -LiteralPath $project
try {
    & (Join-Path $project 'src/python.bat') -m graphics.source.channel_intros
    if ($LASTEXITCODE -ne 0) { throw 'The channel artwork renderer failed.' }
} finally {
    Pop-Location
}
