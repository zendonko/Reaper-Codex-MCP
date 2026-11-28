param(
    [string]$ReaperResourcePath = (Join-Path $env:APPDATA 'REAPER'),
    [string]$PythonExe = 'python',
    [switch]$RegisterCodex
)
$ErrorActionPreference = 'Stop'
if (-not (Test-Path -LiteralPath (Join-Path $ReaperResourcePath 'Effects'))) {
    throw 'Pass the REAPER resource folder shown under Options > Show REAPER resource path.'
}
$source = Join-Path $PSScriptRoot 'GuitarHistory.jsfx'
$dir = Join-Path $ReaperResourcePath 'Effects\CodexGuitarBridge'
$dest = Join-Path $dir 'GuitarHistory.jsfx'
[void][IO.Directory]::CreateDirectory($dir)
if (Test-Path -LiteralPath $dest) {
    if ((Get-FileHash $dest).Hash -ne (Get-FileHash $source).Hash) {
        Copy-Item -LiteralPath $dest -Destination ($dest + '.' + [guid]::NewGuid().ToString('N') + '.bak')
    }
}
Copy-Item -LiteralPath $source -Destination $dest -Force
if (-not (Test-Path -LiteralPath (Join-Path $PSScriptRoot 'config.json'))) {
    Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'config.example.json') -Destination (Join-Path $PSScriptRoot 'config.json')
}
Write-Output "Installed JSFX at $dest"
if ($RegisterCodex) {
    $pythonPath = & $PythonExe -c 'import sys; assert sys.version_info >= (3, 10); print(sys.executable)'
    if ($LASTEXITCODE -ne 0 -or -not $pythonPath) { throw 'Python 3.10+ is required.' }
    & codex mcp add reaper-codex-mcp -- $pythonPath (Join-Path $PSScriptRoot 'server.py')
    if ($LASTEXITCODE -ne 0) { throw 'Codex MCP registration failed.' }
}
