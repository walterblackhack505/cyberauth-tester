@echo off
REM ============================================================
REM  CyberAuth Tester - Windows startup script
REM  Usage:  start.bat         (development: API + Vite dev server)
REM          start.bat prod    (build frontend, serve everything on :8000)
REM ============================================================
setlocal EnableDelayedExpansion
cd /d "%~dp0"

where python >nul 2>nul || (echo [ERROR] Python 3.10+ not found. Install from https://www.python.org/downloads/ and tick "Add to PATH". & pause & exit /b 1)
where npm >nul 2>nul || (echo [ERROR] Node.js 20+ not found. Install from https://nodejs.org/ & pause & exit /b 1)

if not exist ".env" if exist ".env.example" copy ".env.example" ".env" >nul

echo [1/3] Preparing Python environment...
if not exist "backend\.venv\Scripts\python.exe" (
  python -m venv backend\.venv || (echo [ERROR] Could not create virtualenv & pause & exit /b 1)
)
call backend\.venv\Scripts\activate.bat
python -m pip install --upgrade pip >nul
pip install -r backend\requirements.txt || (echo [ERROR] pip install failed & pause & exit /b 1)

echo [2/3] Installing frontend dependencies...
pushd frontend
if not exist "node_modules" (
  call npm install || (popd & echo [ERROR] npm install failed & pause & exit /b 1)
)
popd

if /I "%~1"=="prod" (
  echo [3/3] Building frontend and starting on http://127.0.0.1:8000 ...
  pushd frontend
  call npm run build || (popd & echo [ERROR] Frontend build failed & pause & exit /b 1)
  popd
  start "" http://127.0.0.1:8000
  pushd backend
  python -m app.main
  popd
  exit /b 0
)

echo [3/3] Starting backend (http://127.0.0.1:8000) and frontend (http://127.0.0.1:5173)...
start "CyberAuth API" cmd /k "cd /d %~dp0backend && .venv\Scripts\python.exe -m app.main"
timeout /t 3 /nobreak >nul
start "CyberAuth UI" cmd /k "cd /d %~dp0frontend && npm run dev"
timeout /t 4 /nobreak >nul
start "" http://127.0.0.1:5173
echo.
echo CyberAuth Tester is starting. Close the two console windows to stop it.
endlocal
