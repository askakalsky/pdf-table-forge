@echo off
setlocal
set ROOT=%~dp0
set BACKEND_PORT=8766
set FRONTEND_PORT=5173

echo.
echo  Name Validator
echo  ==============

:: ── backend deps ─────────────────────────────────────────────────────────────
if not exist "%ROOT%backend\.deps_ok" (
    echo  [1/3] Installing Python dependencies...
    pip install -r "%ROOT%backend\requirements.txt" -q
    echo. > "%ROOT%backend\.deps_ok"
) else (
    echo  [1/3] Python dependencies OK
)

:: ── frontend deps ─────────────────────────────────────────────────────────────
if not exist "%ROOT%frontend\node_modules" (
    echo  [2/3] Installing Node dependencies...
    cd /d "%ROOT%frontend"
    call npm install --silent
    cd /d "%ROOT%"
) else (
    echo  [2/3] Node dependencies OK
)

:: ── start servers ─────────────────────────────────────────────────────────────
echo  [3/3] Starting servers...

start "Name Validator — Backend" cmd /k "cd /d "%ROOT%backend" && python main.py"

timeout /t 2 /nobreak >nul

start "Name Validator — Frontend" cmd /k "cd /d "%ROOT%frontend" && npm run dev"

timeout /t 4 /nobreak >nul

echo.
echo  Backend:   http://localhost:%BACKEND_PORT%
echo  Frontend:  http://localhost:%FRONTEND_PORT%  ^<-- open this
echo.

start http://localhost:%FRONTEND_PORT%
