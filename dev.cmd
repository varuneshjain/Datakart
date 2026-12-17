@echo off
rem Starts the backend and the frontend, each in its own window.

if not exist "%~dp0backend\.venv\Scripts\python.exe" (
    echo Backend is not installed. Create backend\.venv first.
    exit /b 1
)

if not exist "%~dp0backend\.env" (
    echo backend\.env is missing. Copy backend\.env.example to backend\.env first.
    exit /b 1
)

if not exist "%~dp0frontend\node_modules" (
    echo Frontend is not installed. Run npm install in the frontend folder first.
    exit /b 1
)

start "MarketMind Backend" /d "%~dp0backend" cmd /k .venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8500
start "MarketMind Frontend" /d "%~dp0frontend" cmd /k npm run dev

echo Backend:  http://127.0.0.1:8500/docs
echo Frontend: http://localhost:3500