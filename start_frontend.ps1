
# Start RAG Local Frontend (React + Vite)

$ErrorActionPreference = 'Stop'

Set-Location -LiteralPath (Join-Path $PSScriptRoot 'frontend')

# Verify npm is available
if (-not (Get-Command npm -ErrorAction SilentlyContinue)) {
    throw "npm was not found. Please check your Node.js installation."
}

# Verify frontend dependencies
if (-not (Test-Path -LiteralPath (Join-Path (Get-Location) 'node_modules'))) {
    throw "node_modules not found. Run npm install first."
}

Write-Host "Starting RAG Local Frontend..." -ForegroundColor Green

npm run dev -- --host 0.0.0.0
