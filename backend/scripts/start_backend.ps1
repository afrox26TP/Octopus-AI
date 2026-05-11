$ErrorActionPreference = 'Stop'

$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$backendDir = Split-Path -Parent $scriptDir
$pythonExe = Join-Path $backendDir '.venv\Scripts\python.exe'

if (-not (Test-Path $pythonExe)) {
    throw "Python venv not found: $pythonExe"
}

Set-Location $backendDir
& $pythonExe -m uvicorn app.main:app --host 0.0.0.0 --port 8000
