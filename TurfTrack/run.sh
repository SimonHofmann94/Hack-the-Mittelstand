#!/bin/bash
set -e

echo "=== WETT STAR Local Startup ==="

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
BACKEND_DIR="$SCRIPT_DIR/backend"
FRONTEND_DIR="$SCRIPT_DIR/frontend"

install_deps() {
    echo "[1/4] Installing backend dependencies..."
    cd "$BACKEND_DIR"
    if [ ! -d "venv" ]; then
        python3 -m venv venv
    fi
    source venv/bin/activate
    pip install -r requirements.txt -q

    echo "[2/4] Installing frontend dependencies..."
    npm install --prefix "$FRONTEND_DIR" --silent
}

start_backend() {
    echo "[3/4] Starting FastAPI backend on :8000..."
    cd "$BACKEND_DIR"
    source venv/bin/activate
    uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload &
    BACKEND_PID=$!
}

start_frontend() {
    echo "[4/4] Starting Angular dev server on :4200..."
    cd "$FRONTEND_DIR"
    npx ng serve --host 0.0.0.0 --port 4200 &
    FRONTEND_PID=$!
}

cleanup() {
    echo ""
    echo "Shutting down servers..."
    kill $BACKEND_PID 2>/dev/null
    kill $FRONTEND_PID 2>/dev/null
    exit 0
}

trap cleanup INT TERM

install_deps
start_backend
start_frontend

echo ""
echo "Backend: http://localhost:8000"
echo "Frontend: http://localhost:4200"
echo "API Docs: http://localhost:8000/docs"
echo ""

wait
