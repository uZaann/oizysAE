@echo off
REM ═══════════════════════════════════════════
REM  oizysAE — Local Dev Startup (Windows)
REM ═══════════════════════════════════════════

cd /d "%~dp0"

echo.
echo ╔══════════════════════════════════════╗
echo ║   oizysAE ^— AERIS Coding Agent      ║
echo ║   Starting local dev...             ║
echo ╚══════════════════════════════════════╝
echo.

if not exist ".env" (
  if exist ".env.example" (
    copy .env.example .env
    echo [!] .env dibuat dari .env.example
    echo [!] Edit .env dan isi API keys dulu!
    pause
  )
)

if not exist "backend\venv\" (
  echo Membuat virtual environment...
  python -m venv backend\venv
)

call backend\venv\Scripts\activate.bat
echo [OK] Virtual environment aktif

pip install -r requirements.txt -q
echo [OK] Dependencies terinstall

echo.
echo [>>] oizysAE berjalan di http://localhost:8000
echo      Ctrl+C untuk stop
echo.

cd backend
uvicorn main:app --reload --host 0.0.0.0 --port 8000
