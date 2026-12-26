$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot)
& .venv/Scripts/python.exe main.py @args
exit $LASTEXITCODE
