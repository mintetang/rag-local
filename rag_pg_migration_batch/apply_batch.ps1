$ErrorActionPreference = "Stop"
$root = "C:\Projects\rag-local"
$patch = Join-Path $PSScriptRoot "patch"

# Safety backups before replacing any source files
$stamp = Get-Date -Format "yyyyMMdd_HHmmss"
$backup = Join-Path $root "pg_migration_backup_$stamp"
New-Item -ItemType Directory -Path $backup -Force | Out-Null
$targets = @(
  "app\config.py",
  "app\db.py",
  "app\retrieval\vector_store.py",
  "app\ingestion\pipeline.py",
  "app\api\routes.py",
  "app\api\schemas.py",
  "frontend\src\App.jsx",
  "frontend\src\api.js",
  "frontend\src\App.css"
)
foreach ($relative in $targets) {
  $source = Join-Path $root $relative
  if (Test-Path $source) {
    $dest = Join-Path $backup $relative
    New-Item -ItemType Directory -Path (Split-Path $dest) -Force | Out-Null
    Copy-Item $source $dest -Force
  }
}

# Apply files from the patch folder
foreach ($relative in $targets) {
  $source = Join-Path $patch $relative
  if (Test-Path $source) {
    Copy-Item $source (Join-Path $root $relative) -Force
  }
}

# Back up .env without exposing its contents, then append missing PostgreSQL keys.
$envFile = Join-Path $root ".env"
if (Test-Path $envFile) { Copy-Item $envFile (Join-Path $backup ".env") -Force }
$envText = if (Test-Path $envFile) { Get-Content $envFile -Raw } else { "" }
$appendLines = @()
foreach ($line in @("PG_HOST=192.168.70.128", "PG_PORT=5432", "PG_DATABASE=vectordb", "PG_USER=rag_local_app", "PG_PASSWORD=", "PG_SCHEMA=rag_local")) {
  $key = $line.Split("=", 2)[0]
  if ($envText -notmatch "(?m)^$([regex]::Escape($key))=") { $appendLines += $line }
}
if ($appendLines.Count -gt 0) {
  Add-Content -Path $envFile -Value ("`n# PostgreSQL storage for Local RAG`n" + ($appendLines -join "`n"))
}
Write-Host "Patch files installed. Backup folder: $backup" -ForegroundColor Green
Write-Host "PostgreSQL settings were appended if missing. Edit .env and set PG_PASSWORD before starting the backend." -ForegroundColor Yellow
Write-Host "Next: install psycopg, configure PostgreSQL credentials in .env, then restart the backend." -ForegroundColor Yellow
