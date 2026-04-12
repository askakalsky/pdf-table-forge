@echo off
setlocal enabledelayedexpansion

echo ================================================
echo  MinerU Setup Script for Windows
echo  Python 3.11 (recommended) + venv
echo ================================================
echo.

:: --- Проверка Python ---
python --version >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Python не найден в PATH.
    echo.
    echo Установи Python 3.11 отсюда:
    echo   https://www.python.org/downloads/release/python-3119/
    echo При установке поставь галочку "Add Python to PATH"
    echo.
    pause
    exit /b 1
)

for /f "tokens=2" %%v in ('python --version 2^>^&1') do set PY_VER=%%v
echo [OK] Найден Python %PY_VER%

:: Проверка версии (нужна 3.10-3.12 для Windows)
for /f "tokens=1,2 delims=." %%a in ("%PY_VER%") do (
    set PY_MAJOR=%%a
    set PY_MINOR=%%b
)
if %PY_MINOR% GTR 12 (
    echo [WARN] Python %PY_VER% - на Windows MinerU поддерживает 3.10-3.12.
    echo        Продолжаю, но возможны проблемы с пакетом ray.
    echo.
)
echo.

:: --- Создание venv ---
set VENV_DIR=mineru_env

if exist "%VENV_DIR%" (
    echo [INFO] Окружение "%VENV_DIR%" уже существует, пропускаю создание.
) else (
    echo [1/4] Создаю виртуальное окружение "%VENV_DIR%"...
    python -m venv %VENV_DIR%
    if errorlevel 1 (
        echo [ERROR] Не удалось создать venv.
        pause
        exit /b 1
    )
    echo [OK] Окружение создано.
)
echo.

:: --- Активация venv ---
call "%VENV_DIR%\Scripts\activate.bat"
echo [OK] Окружение активировано.
echo.

:: --- Обновление pip ---
echo [2/4] Обновляю pip...
python -m pip install --upgrade pip --quiet
echo [OK] pip обновлён.
echo.

:: --- Установка uv (рекомендован официально) ---
echo [3/4] Устанавливаю uv (быстрый установщик пакетов)...
pip install uv --quiet
echo [OK] uv установлен.
echo.

:: --- Установка MinerU ---
echo [4/4] Устанавливаю MinerU[all]...
echo     (Это займёт несколько минут, скачиваются зависимости)
echo.
uv pip install -U "mineru[all]"

if errorlevel 1 (
    echo.
    echo [WARN] uv завершился с ошибкой, пробую через pip...
    pip install -U "mineru[all]"
    if errorlevel 1 (
        echo [ERROR] Установка не удалась. Проверь логи выше.
        pause
        exit /b 1
    )
)

echo.
echo ================================================
echo  Установка завершена успешно!
echo ================================================
echo.
echo Как использовать:
echo   1. Активировать окружение:
echo      %VENV_DIR%\Scripts\activate.bat
echo.
echo   2. Конвертировать PDF:
echo      mineru -p document.pdf -o output\
echo.
echo   3. Запустить WebUI:
echo      mineru-gradio
echo.
echo   4. Только CPU (без GPU):
echo      mineru -p document.pdf -o output\ -b pipeline
echo.
pause