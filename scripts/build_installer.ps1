param([string]$Compiler = $env:INNO_SETUP_PATH)
$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot)
if (!$Compiler) {
    $command = Get-Command ISCC.exe -ErrorAction SilentlyContinue
    $Compiler = if ($command) { $command.Source } else { "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe" }
}
if (!(Test-Path -LiteralPath $Compiler)) { throw 'Provide the path to ISCC.exe with -Compiler.' }
$version = & .venv/Scripts/python.exe -c 'from app.version import VERSION; print(VERSION)'
if ($LASTEXITCODE) { throw 'Cannot read application version.' }
& $Compiler "/DStudioVersion=$version" installer/LocalAIStudio.iss
if ($LASTEXITCODE) { throw 'Inno Setup compilation failed.' }
$name = "LocalAIStudio_Setup_v${version}_x64.exe"
$hash = (Get-FileHash -Algorithm SHA256 "release/$name").Hash.ToLowerInvariant()
Set-Content -Encoding ascii 'release/SHA256SUMS.txt' "$hash  $name"
