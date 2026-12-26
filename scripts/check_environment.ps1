Set-Location (Split-Path $PSScriptRoot)
py -0p
git --version
Get-PSDrive (Get-Location).Drive.Name
nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv
foreach ($url in @('http://127.0.0.1:8188/system_stats', 'http://127.0.0.1:11434/api/tags')) {
    try {
        $response = Invoke-WebRequest $url -UseBasicParsing -TimeoutSec 3
        Write-Output "$url - $($response.StatusCode)"
    } catch { Write-Warning "$url is unavailable" }
}
