
#!/bin/bash

# ============================================================
# PARKSPHERE - SINGLE COMMAND STARTUP
# macOS | Raspberry Pi OS | Linux
# ============================================================

set -Eeuo pipefail

cd "$(dirname "$0")"

PROJECT_DIR="$(pwd)"

umask 077

SERVER_PID=""
CONTROLLER_PID=""

# ============================================================
# ENVIRONMENT CONFIGURATION
# ============================================================

if [ ! -f ".env" ]; then
    echo "[ERROR] Configuration file .env is missing."
    echo "Complete the initial setup first."
    exit 1
fi

set -a
source "$PROJECT_DIR/.env"
set +a

# ============================================================
# PYTHON ENVIRONMENT
# ============================================================

if [ -x ".venv/bin/python" ]; then

    PYTHON_BIN="$PROJECT_DIR/.venv/bin/python"

elif [ -x "venv/bin/python" ]; then

    PYTHON_BIN="$PROJECT_DIR/venv/bin/python"

else

    echo "[ERROR] Python virtual environment not found."
    echo "Complete the initial setup first."
    exit 1

fi

# ============================================================
# STARTUP VALIDATION
# ============================================================

export HOST="127.0.0.1"
export PORT=5001
export SERVER_URL="http://127.0.0.1:5001"
export SIMULATION_MODE=true

export DATABASE_PATH="$PROJECT_DIR/test_data/simulation.db"

export QR_FOLDER="$PROJECT_DIR/test_data/private_qr"

export PYTHONUNBUFFERED=1
if [[ "$(uname -s)" == Darwin ]] && command -v brew >/dev/null; then
    export DYLD_FALLBACK_LIBRARY_PATH="$(brew --prefix)/lib:${DYLD_FALLBACK_LIBRARY_PATH:-}"
fi

if [ -z "${SECRET_KEY:-}" ]; then

    echo "[ERROR] SECRET_KEY is missing."
    exit 1

fi

if [ -z "${HARDWARE_API_KEY:-}" ]; then

    echo "[ERROR] HARDWARE_API_KEY is missing."
    exit 1

fi

mkdir -p logs
mkdir -p test_data

# ============================================================
# CONTROLLED SHUTDOWN
# ============================================================

cleanup() {

    trap - EXIT INT TERM

    echo ""
    echo "[ParkSphere] Stopping services..."

    if [ -n "$CONTROLLER_PID" ]; then
        kill "$CONTROLLER_PID" 2>/dev/null || true
        wait "$CONTROLLER_PID" 2>/dev/null || true
    fi

    if [ -n "$SERVER_PID" ]; then
        kill "$SERVER_PID" 2>/dev/null || true
        wait "$SERVER_PID" 2>/dev/null || true
    fi

    echo "[ParkSphere] Services stopped."

}

trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

# ============================================================
# PORT AVAILABILITY CHECK
# ============================================================

"$PYTHON_BIN" - <<'PYTHON'
import socket
import sys

with socket.socket() as sock:
    try:
        sock.bind(("127.0.0.1", 5001))
    except OSError:
        print("[ERROR] Port 5001 is already in use.")
        sys.exit(1)
PYTHON

# ============================================================
# STARTUP BANNER
# ============================================================

echo "======================================================"
echo "             PARKSPHERE SMART PARKING"
echo "======================================================"
echo "Mode       : SOFTWARE SIMULATION"
echo "Server     : http://127.0.0.1:5001"
echo "Database   : Separate test database"
echo "Controller : Raspberry Pi software test"
echo "Payments   : DEMO"
echo "GPIO       : DISABLED"
echo "======================================================"

# ============================================================
# START WEB APPLICATION
# ============================================================

echo "[1/3] Starting web application..."

"$PYTHON_BIN" app.py \
    >> logs/server.log 2>&1 &

SERVER_PID=$!

# ============================================================
# WAIT FOR SERVER
# ============================================================

echo "[2/3] Waiting for server initialization..."

READY=false

for attempt in $(seq 1 60); do

    if ! kill -0 "$SERVER_PID" 2>/dev/null; then

        echo "[ERROR] Web server stopped unexpectedly."
        echo "Check logs/server.log"
        exit 1

    fi

    if "$PYTHON_BIN" - <<'PYTHON'
import urllib.request
import sys

try:
    with urllib.request.urlopen(
        "http://127.0.0.1:5001/login",
        timeout=1
    ) as response:
        sys.exit(0 if response.status == 200 else 1)
except Exception:
    sys.exit(1)
PYTHON
    then
        READY=true
        break
    fi

    sleep 1

done

if [ "$READY" != "true" ]; then

    echo "[ERROR] Server startup timed out."
    echo "Check logs/server.log"
    exit 1

fi

# ============================================================
# START SOFTWARE TEST CONTROLLER
# ============================================================

echo "[3/3] Starting software test controller..."

"$PYTHON_BIN" raspberry_pi/rpi_full_system.py \
    >> logs/controller_console.log 2>&1 &

CONTROLLER_PID=$!

sleep 2

if ! kill -0 "$CONTROLLER_PID" 2>/dev/null; then

    echo "[ERROR] Controller failed to start."
    echo "Check logs/controller_console.log"
    exit 1

fi

# ============================================================
# OPEN APPLICATION
# ============================================================

echo ""
echo "======================================================"
echo "ParkSphere services are running."
echo "Open: http://127.0.0.1:5001"
echo ""
echo "Press Ctrl+C to stop all services."
echo "======================================================"

if [ "$(uname -s)" = "Darwin" ]; then

    open "http://127.0.0.1:5001" || true

fi

# ============================================================
# MONITOR RUNNING SERVICES
# ============================================================

while true; do

    if ! kill -0 "$SERVER_PID" 2>/dev/null; then

        echo "[ERROR] Web server stopped."
        exit 1

    fi

    if ! kill -0 "$CONTROLLER_PID" 2>/dev/null; then

        echo "[ERROR] Controller stopped."
        exit 1

    fi

    sleep 2

done
