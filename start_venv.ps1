# Start the virtual environment and run the FastAPI application.

$ErrorActionPreference = 'Stop'

# Run from the directory containing this script.
Set-Location -LiteralPath $PSScriptRoot

$activateScript = Join-Path $PSScriptRoot '.venv\Scripts\Activate.ps1'

if (-not (Test-Path -LiteralPath $activateScript)) {
    throw "Virtual environment activation script not found: $activateScript"
}

# Activate the virtual environment for this script and its child processes.
. $activateScript

# Start the FastAPI application with automatic reload.
uvicorn app.api.main:app --reload --host 0.0.0.0 --port 8000
