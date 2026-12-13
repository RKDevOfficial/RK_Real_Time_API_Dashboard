$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$cache = Join-Path (Split-Path (Split-Path $PSScriptRoot -Parent) -Parent) 'Shared_Resources\Python_Cache'
New-Item -ItemType Directory -Force $cache | Out-Null
$env:PIP_CACHE_DIR = $cache
if (-not (Test-Path '.venv\Scripts\python.exe')) {
    python -m venv .venv
    if ($LASTEXITCODE -ne 0) { throw 'Virtual environment creation failed.' }
}
$python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
& $python -m pip install -r requirements.txt
if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed.' }
& $python -m pytest tests -q
if ($LASTEXITCODE -ne 0) { throw 'Tests failed.' }
Write-Host 'Setup complete. Run .\.venv\Scripts\python.exe app.py' -ForegroundColor Green
