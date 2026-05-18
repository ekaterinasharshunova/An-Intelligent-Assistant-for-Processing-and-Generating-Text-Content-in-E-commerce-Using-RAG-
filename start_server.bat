@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"

if not exist "app\main.py" (
    echo ERROR: start_server.bat must be in the project root near app\main.py
    pause
    exit /b 1
)

if not exist "logs" mkdir "logs"
for /f %%i in ('powershell -NoProfile -Command "Get-Date -Format yyyyMMdd_HHmmss"') do set "STAMP=%%i"
set "LOG_FILE=%CD%\logs\server_%STAMP%.log"

echo ============================================================
echo AI Assistant E-Commerce
echo Project: %CD%
echo Log: %LOG_FILE%
echo ============================================================
echo.

echo ============================================================>>"%LOG_FILE%"
echo AI Assistant E-Commerce server start>>"%LOG_FILE%"
echo Time: %DATE% %TIME%>>"%LOG_FILE%"
echo Project: %CD%>>"%LOG_FILE%"
echo ============================================================>>"%LOG_FILE%"

if not exist "venv\Scripts\python.exe" (
    echo Virtual environment was not found. Creating venv...
    echo Virtual environment was not found. Creating venv...>>"%LOG_FILE%"
    python -m venv venv >>"%LOG_FILE%" 2>&1
    if errorlevel 1 goto fail
)

set "PYTHON_CMD=%CD%\venv\Scripts\python.exe"
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
set "PYTHONUNBUFFERED=1"

echo Python: %PYTHON_CMD%
echo Python: %PYTHON_CMD%>>"%LOG_FILE%"

"%PYTHON_CMD%" -c "import fastapi, uvicorn, langchain_chroma, chromadb, openpyxl" >nul 2>nul
if errorlevel 1 (
    echo Base dependencies are missing. Installing requirements.txt...
    echo Base dependencies are missing. Installing requirements.txt...>>"%LOG_FILE%"
    "%PYTHON_CMD%" -m pip install --upgrade pip >>"%LOG_FILE%" 2>&1
    if errorlevel 1 goto fail
    "%PYTHON_CMD%" -m pip install -r requirements.txt >>"%LOG_FILE%" 2>&1
    if errorlevel 1 goto fail
)

if not exist ".env" (
    echo.
    echo .env was not found.
    echo .env was not found.>>"%LOG_FILE%"
    if exist ".env.example" (
        copy ".env.example" ".env" >nul
        echo Created .env from .env.example.
        echo Created .env from .env.example.>>"%LOG_FILE%"
    )
    echo Please copy settings from the old project .env or edit the new .env.
    echo Required: LLM_PROVIDER and API/model paths.
    echo Please copy settings from the old project .env or edit the new .env.>>"%LOG_FILE%"
    goto fail
)

set "LLM_PROVIDER="
for /f "tokens=1,* delims==" %%a in ('findstr /b /i "LLM_PROVIDER=" ".env"') do set "LLM_PROVIDER=%%b"
echo LLM_PROVIDER=%LLM_PROVIDER%
echo LLM_PROVIDER=%LLM_PROVIDER%>>"%LOG_FILE%"
findstr /b /i "QWEN_BASE_MODEL= QWEN_ADAPTER_PATH= QWEN_USE_ADAPTER= QWEN_MAX_NEW_TOKENS= QWEN_MAX_TIME_SECONDS= QWEN_FALLBACK_ON_ERROR= EMBEDDINGS_PROVIDER=" ".env" 2>nul >>"%LOG_FILE%"

if /i "%LLM_PROVIDER%"=="qwen" (
    "%PYTHON_CMD%" -c "import torch, transformers, peft, safetensors, accelerate" >nul 2>nul
    if errorlevel 1 (
        echo Qwen dependencies are missing. Installing requirements-qwen.txt...
        echo Qwen dependencies are missing. Installing requirements-qwen.txt...>>"%LOG_FILE%"
        "%PYTHON_CMD%" -m pip install -r requirements-qwen.txt >>"%LOG_FILE%" 2>&1
        if errorlevel 1 goto fail
    )
)

echo Running diagnostics...
echo Running diagnostics...>>"%LOG_FILE%"
"%PYTHON_CMD%" diagnose.py >>"%LOG_FILE%" 2>&1
if errorlevel 1 goto fail
type "%LOG_FILE%"

echo ============================================================
echo Starting server: http://127.0.0.1:8000
echo ============================================================
echo ============================================================>>"%LOG_FILE%"
echo Starting server: http://127.0.0.1:8000>>"%LOG_FILE%"
echo ============================================================>>"%LOG_FILE%"

"%PYTHON_CMD%" -u scripts\start_with_healthcheck.py "%LOG_FILE%"

set "EXIT_CODE=%ERRORLEVEL%"
echo.
echo Server stopped. Exit code: %EXIT_CODE%
echo Log saved to:
echo %LOG_FILE%
echo.
pause
exit /b %EXIT_CODE%

:fail
set "EXIT_CODE=%ERRORLEVEL%"
if "%EXIT_CODE%"=="0" set "EXIT_CODE=1"
echo.
echo Startup stopped. Exit code: %EXIT_CODE%
echo Log saved to:
echo %LOG_FILE%
echo.
pause
exit /b %EXIT_CODE%
