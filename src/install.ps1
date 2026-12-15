$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath (Join-Path $PSScriptRoot '..')
$ProgressPreference = 'SilentlyContinue'
$download = '.local'
New-Item -ItemType Directory -Path $download -Force | Out-Null
if ($env:PROCESSOR_ARCHITECTURE -ne 'AMD64' -and $env:PROCESSOR_ARCHITEW6432 -ne 'AMD64') {
    throw 'The bundled installer targets Windows x64. On another architecture, install Python 3.13, create .venv and run pip install -r requirements.txt.'
}
$runtime = '.local/python/python.exe'
if (!(Test-Path -LiteralPath $runtime)) {
    $archive = '.local/python.zip'
    Invoke-WebRequest -UseBasicParsing -Uri 'https://www.python.org/ftp/python/3.13.12/python-3.13.12-embed-amd64.zip' -OutFile $archive -TimeoutSec 60
    $expected = '76f238f606250c87c6beac75dccd35ee99070a13490555936abb6cb64ecce3d0'
    if ((Get-FileHash -LiteralPath $archive -Algorithm SHA256).Hash -ne $expected) {
        throw 'Python archive failed the python.org SHA-256 check.'
    }
    Expand-Archive -LiteralPath $archive -DestinationPath '.local/python' -Force
}
$paths = '.local/python/python313._pth'
$existing = Get-Content -LiteralPath $paths
foreach ($relative in @('..\..','..\packages')) {
    if ($relative -notin $existing) { Add-Content -LiteralPath $paths -Value $relative }
}
$pip = '.local/pip.pyz'
if (!(Test-Path -LiteralPath $pip)) {
    Invoke-WebRequest -UseBasicParsing -Uri 'https://bootstrap.pypa.io/pip/pip.pyz' -OutFile $pip -TimeoutSec 60
}
& $runtime $pip install --disable-pip-version-check --no-cache-dir --only-binary=:all: --target .local/packages -r requirements.txt
if ($LASTEXITCODE -ne 0) { throw 'Package installation failed.' }
& $runtime -c 'import discord, PIL, qrcode'
if ($LASTEXITCODE -ne 0) { throw 'Package import check failed.' }
Write-Host 'Installed the pinned Python runtime and project packages locally.'
