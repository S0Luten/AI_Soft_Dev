param([string]$Compiler = $env:INNO_SETUP_PATH, [switch]$WithEngines, [switch]$Light)
$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot)
if (!$Compiler) {
    $command = Get-Command ISCC.exe -ErrorAction SilentlyContinue
    $Compiler = if ($command) { $command.Source } else { "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe" }
}
if (!(Test-Path -LiteralPath $Compiler)) { throw 'Provide the path to ISCC.exe with -Compiler.' }
$version = & .venv/Scripts/python.exe -c 'from app.version import VERSION; print(VERSION)'
if ($LASTEXITCODE) { throw 'Cannot read application version.' }
$defines = @("/DStudioVersion=$version")
if ($WithEngines -and $Light) { throw "Choose one package type." }
if (!$WithEngines) {
    $out = 'release'
    $base = "LocalAIStudio_Setup_v${version}_x64"
} else {
    $out = 'release/Full'
    $base = "Sad0Loje_SoftDev_${version}_Setup"
    foreach ($required in @('ComfyUI/ComfyUI/main.py','ComfyUI/ComfyUI/LICENSE',
        'ComfyUI/python_embeded/python.exe','ComfyUI/python_embeded/python312._pth',
        'ComfyUI/python_embeded/Lib/site-packages/torch/__init__.py',
        'llama.cpp/LICENSE-llama.cpp','llama.cpp/llama-server.exe','llama.cpp/llama.dll','llama.cpp/llama-server-impl.dll')) {
        if (!(Test-Path -LiteralPath "engines/$required" -PathType Leaf)) {
            throw "Missing engines/$required. See docs/BUILD-FULL.md. Omit -WithEngines to build the base installer."
        }
    }
    $defines += '/DWithEngines'
}
& $Compiler @defines installer/LocalAIStudio.iss
if ($LASTEXITCODE) { throw 'Inno Setup compilation failed.' }
$files = @(Get-ChildItem -LiteralPath $out -File | Where-Object {
    $_.Name -eq "$base.exe" -or $_.Name -like "$base-*.bin"
})
if ($WithEngines -and $files.Count -lt 2) { throw 'Missing setup data.' }
$checksums = foreach ($file in $files) {
    $hash = (Get-FileHash -Algorithm SHA256 -LiteralPath $file.FullName).Hash.ToLowerInvariant()
    "$hash  $($file.Name)"
}
Set-Content -Encoding ascii "$out/SHA256SUMS.txt" $checksums
