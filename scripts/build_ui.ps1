# Build the web UI and copy it to where FastAPI serves it.
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "../web")
npm ci
if ($LASTEXITCODE) { exit $LASTEXITCODE }
npm run build
if ($LASTEXITCODE) { exit $LASTEXITCODE }
$target = "../backend/app/static_ui"
if (Test-Path $target) { Remove-Item -Recurse -Force $target }
Copy-Item -Recurse out $target
Write-Host "UI copied to backend/app/static_ui"
