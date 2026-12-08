# Runs the backend test suite against MySQL 8.4 and PostgreSQL 17 in Docker.
# Usage (from the repository root):  .\scripts\test-all-dbs.ps1
#   -Keep   leave the test databases running afterwards (faster next run)
param([switch]$Keep)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$compose = Join-Path $root "deploy\compose.test.yml"
$python = Join-Path $root "backend\.venv\Scripts\python.exe"

docker compose -f $compose up -d --wait
if ($LASTEXITCODE -ne 0) { throw "Could not start the test databases." }

$engines = @(
    @{ Name = "MySQL 8.4"; Engine = "mysql"; Port = "53306"; User = "root" },
    @{ Name = "PostgreSQL 17"; Engine = "postgresql"; Port = "55432"; User = "postgres" }
)
$failed = @()
Push-Location (Join-Path $root "backend")
try {
    foreach ($db in $engines) {
        Write-Host "`n=== $($db.Name) ===" -ForegroundColor Cyan
        $env:DB_ENGINE = $db.Engine
        $env:DB_HOST = "127.0.0.1"
        $env:DB_PORT = $db.Port
        $env:DB_USER = $db.User
        $env:DB_PASSWORD = "test"
        $env:DB_NAME = "hotel"
        & $python -m pytest -q --create-db
        if ($LASTEXITCODE -ne 0) { $failed += $db.Name }
    }
}
finally {
    Pop-Location
    foreach ($name in "DB_ENGINE", "DB_HOST", "DB_PORT", "DB_USER", "DB_PASSWORD", "DB_NAME") {
        Remove-Item "Env:$name" -ErrorAction SilentlyContinue
    }
    if (-not $Keep) { docker compose -f $compose down | Out-Null }
}

if ($failed) { Write-Host "`nFAILED on: $($failed -join ', ')" -ForegroundColor Red; exit 1 }
Write-Host "`nAll tests passed on MySQL and PostgreSQL." -ForegroundColor Green
