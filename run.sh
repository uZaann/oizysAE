#!/bin/bash
# ══════════════════════════════════════════════
#  oizysAE — Local Dev Startup (Mac/Linux)
# ══════════════════════════════════════════════

set -e
cd "$(dirname "$0")"

echo ""
echo "╔══════════════════════════════════════╗"
echo "║   oizysAE — AERIS Coding Agent      ║"
echo "║   Starting local dev...             ║"
echo "╚══════════════════════════════════════╝"
echo ""

# Check Python
if ! command -v python3 &>/dev/null; then
  echo "[ERROR] Python 3 not found. Install: https://python3.org"
  exit 1
fi
echo "[OK] $(python3 --version)"

# Check .env at root
if [ ! -f ".env" ]; then
  if [ -f ".env.example" ]; then
    cp .env.example .env
    echo ""
    echo "[!] .env dibuat dari .env.example"
    echo "[!] Edit .env dan isi API keys dulu!"
    echo ""
    read -p "Tekan Enter setelah mengisi API keys..."
  fi
fi

# Create venv if not exists
if [ ! -d "backend/venv" ]; then
  echo "Membuat virtual environment..."
  python3 -m venv backend/venv
fi

source backend/venv/bin/activate
echo "[OK] Virtual environment aktif"

pip install -r requirements.txt -q
echo "[OK] Dependencies terinstall"

echo ""
echo "[>>] oizysAE berjalan di http://localhost:8000"
echo "     Ctrl+C untuk stop"
echo ""

cd backend
uvicorn main:app --reload --host 0.0.0.0 --port 8000
