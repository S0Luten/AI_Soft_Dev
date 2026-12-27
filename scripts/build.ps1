$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot)
& .venv/Scripts/ruff.exe check .
if ($LASTEXITCODE) { throw 'Lint failed.' }
& .venv/Scripts/ruff.exe format --check .
if ($LASTEXITCODE) { throw 'Format check failed.' }
$env:QT_QPA_PLATFORM = 'offscreen'
& .venv/Scripts/python.exe -m pytest -m 'not live'
if ($LASTEXITCODE) { throw 'Tests failed.' }
Push-Location frontend
try {
    & npm.cmd ci
    if ($LASTEXITCODE) { throw 'Could not install React dependencies.' }
    & npm.cmd run build
    if ($LASTEXITCODE) { throw 'Could not build the React interface.' }
} finally {
    Pop-Location
}
& .venv/Scripts/python.exe -m PyInstaller --noconfirm packaging/LocalAIStudio.spec
if ($LASTEXITCODE) { throw 'PyInstaller failed.' }
$env:QT_QPA_PLATFORM = 'windows'
$process = Start-Process -FilePath 'dist/LocalAIStudio/LocalAIStudio.exe' -ArgumentList '--smoke --config data/packaged-smoke.yaml' -Wait -PassThru -WindowStyle Hidden
if ($process.ExitCode) { throw "Frozen application smoke test failed: $($process.ExitCode)" }
