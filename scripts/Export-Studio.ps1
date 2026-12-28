param(
    [Parameter(Mandatory=$true)][string]$Destination,
    [switch]$IncludeModels,
    [switch]$Verify
)
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Split-Path -Parent $PSScriptRoot)).Path
$dest = [IO.Path]::GetFullPath($Destination)
if ((Test-Path -LiteralPath $dest) -or $dest.StartsWith($root + '\',[StringComparison]::OrdinalIgnoreCase)) {
    throw 'Choose a new folder outside the current installation.'
}
$entries = @('LocalAIStudio.exe','_internal','engines','scripts/detail_mask.py','scripts/Export-Studio.ps1','data/detail-env/Lib/site-packages','data/detail-env/hand_landmarker.task','data/detail-env/blaze_face_short_range.tflite','docs/TAGS.ru.md','MODELS.md')
if ($IncludeModels) { $entries += 'models' }
New-Item -ItemType Directory -Path $dest | Out-Null
foreach ($entry in $entries) {
    $source = Join-Path $root $entry
    if (!(Test-Path -LiteralPath $source)) { Write-Warning "Missing $entry"; continue }
    $files = Get-ChildItem -LiteralPath $source -File -Recurse
    if (Test-Path -LiteralPath $source -PathType Leaf) { $files = @(Get-Item -LiteralPath $source) }
    foreach ($file in $files) {
        $relative = $file.FullName.Substring($root.Length+1)
        if ($relative -match '(^|\\)(__pycache__|\.git|\.ollama)(\\|$)|^engines\\ComfyUI\\ComfyUI\\(input|output|temp|user)\\') {continue}
        $target = Join-Path $dest $relative
        [IO.Directory]::CreateDirectory((Split-Path -Parent $target)) | Out-Null
        Copy-Item -LiteralPath $file.FullName -Destination $target
        if ($Verify -and (Get-FileHash -LiteralPath $file.FullName).Hash -ne (Get-FileHash -LiteralPath $target).Hash) {
            throw "Copy failed verification: $relative"
        }
    }
}
Write-Output $dest
