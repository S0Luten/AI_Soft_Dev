param([string]$Tag, [string]$Compiler = $env:INNO_SETUP_PATH, [switch]$WithEngines, [switch]$Light)
$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot)
$version = & .venv/Scripts/python.exe -c 'from app.version import VERSION; print(VERSION)'
if ($LASTEXITCODE) { throw 'Cannot read application version.' }
if ($Tag -and $Tag -ne "v$version") { throw 'Tag must match app/version.py.' }
& "$PSScriptRoot/build.ps1"
& "$PSScriptRoot/build_installer.ps1" -Compiler $Compiler -Light:$Light -WithEngines:$WithEngines
