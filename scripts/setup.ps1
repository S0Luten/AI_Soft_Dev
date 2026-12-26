$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot)
py -3.12 -c "import struct; assert struct.calcsize('P') == 8"
if ($LASTEXITCODE) { throw 'Python 3.12 x64 is required.' }
if (!(Test-Path .venv/Scripts/python.exe)) {
    py -3.12 -m venv .venv
    if ($LASTEXITCODE) { throw 'Virtual environment creation failed.' }
}
& .venv/Scripts/python.exe -m pip --disable-pip-version-check install --no-cache-dir -r requirements-dev.txt
if ($LASTEXITCODE) { throw 'Dependency installation failed.' }
