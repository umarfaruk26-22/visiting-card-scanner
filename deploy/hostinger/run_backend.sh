#!/bin/bash
APP_DIR="/home/u121474497/cardscanner_app"
SRC_DIR="$APP_DIR/src"
SOCK="$APP_DIR/fastapi.sock"
PID_FILE="$APP_DIR/backend.pid"
VENV_PYTHON="$APP_DIR/venv/bin/python"
BOOT_LOG="$APP_DIR/backend.log"

export OMP_NUM_THREADS=1
export OPENBLAS_NUM_THREADS=1
export MKL_NUM_THREADS=1
export NUMEXPR_NUM_THREADS=1
export VECLIB_MAXIMUM_THREADS=1
export PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK=True

if [ -S "$SOCK" ]; then
    RESP=$(curl -s -m 2 --unix-socket "$SOCK" http://localhost/api/health 2>/dev/null || true)
    if echo "$RESP" | grep -q '"status":"ok"'; then
        exit 0
    fi
fi

# Do not spawn a duplicate backend if one is already booting
if [ -f "$PID_FILE" ]; then
    OLD_PID=$(cat "$PID_FILE" 2>/dev/null || true)
    if [ -n "$OLD_PID" ] && kill -0 "$OLD_PID" 2>/dev/null; then
        exit 0
    fi
    rm -f "$PID_FILE"
fi

rm -f "$SOCK"
cd "$SRC_DIR" || exit 1
nohup "$VENV_PYTHON" -m uvicorn backend.main:app --uds "$SOCK" --workers 1 >> "$BOOT_LOG" 2>&1 < /dev/null &
NEW_PID=$!
echo "$NEW_PID" > "$PID_FILE"

# Wait for PaddleOCR preload + uvicorn socket bind, then set socket permissions
for _ in $(seq 1 120); do
    if [ -S "$SOCK" ]; then
        chmod 666 "$SOCK" 2>/dev/null || true
        exit 0
    fi
    if ! kill -0 "$NEW_PID" 2>/dev/null; then
        rm -f "$PID_FILE"
        exit 1
    fi
    sleep 0.5
done
