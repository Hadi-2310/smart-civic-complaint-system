# Launch Phase 2.1 services locally (ML Intelligence + Intake Backend + Citizen/Review UI)
$root = Split-Path -Parent $MyInvocation.MyCommand.Path

Write-Host "Starting ML Intelligence Service (port 5001)..." -ForegroundColor Cyan
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$root\ml_service'; .\.venv\Scripts\python.exe app.py"

Write-Host "Starting Flask Intake API (port 5000)..." -ForegroundColor Cyan
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$root\backend'; .\.venv\Scripts\python.exe app.py"

Write-Host "Starting React Vite Frontend (port 5173)..." -ForegroundColor Cyan
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$root\frontend'; npm run dev"

Write-Host "Phase 2.1 services launched! Open http://localhost:5173" -ForegroundColor Green
