
#!/bin/bash

# ============================================================
# PARKSPHERE - ONE-TIME AUTOMATIC SETUP
# macOS | Raspberry Pi OS | Linux
# ============================================================

set -Eeuo pipefail

cd "$(dirname "$0")"

PROJECT_DIR="$(pwd)"
OS="$(uname -s)"

umask 077

trap 'echo "[ERROR] Setup failed at line $LINENO."' ERR

echo "======================================================"
echo "             PARKSPHERE AUTOMATIC SETUP"
echo "======================================================"

# ============================================================
# CHECK REQUIRED PROJECT FILES
# ============================================================

for file in \
    app.py \
    config.py \
    database.py \
    models.py \
    schema.sql \
    seed_data.py \
    requirements.txt \
    run.sh \
    simulation_sensors.json \
    raspberry_pi/rpi_full_system.py \
    raspberry_pi/gpio_controller.py
do

    if [ ! -f "$file" ]; then
        echo "[ERROR] Missing file: $file"
        exit 1
    fi

done

# ============================================================
# SYSTEM DEPENDENCIES
# ============================================================

echo "[1/8] Checking system dependencies..."

if [ "$OS" = "Darwin" ]; then

    echo "[SYSTEM] macOS detected."

    if ! command -v brew >/dev/null 2>&1; then

        echo "[ERROR] Homebrew is required."
        echo "Install Homebrew from https://brew.sh"
        exit 1

    fi

    brew list --versions python@3.12 >/dev/null 2>&1 || brew install python@3.12
    brew list --versions zbar >/dev/null 2>&1 || brew install zbar

    PYTHON_BIN="$(brew --prefix python@3.12)/bin/python3.12"

    export DYLD_FALLBACK_LIBRARY_PATH="$(brew --prefix)/lib:${DYLD_FALLBACK_LIBRARY_PATH:-}"

elif [ "$OS" = "Linux" ]; then

    echo "[SYSTEM] Linux detected."

    if ! command -v apt-get >/dev/null 2>&1; then

        echo "[ERROR] Debian-based Linux is required."
        exit 1

    fi

    sudo apt-get update

    sudo apt-get install -y \
        python3 \
        python3-pip \
        python3-venv \
        python3-opencv \
        python3-numpy \
        libzbar0

    if grep -aq "Raspberry Pi" /proc/device-tree/model 2>/dev/null; then
        sudo apt-get install -y python3-rpi.gpio
    fi

    PYTHON_BIN="python3"

else

    echo "[ERROR] Unsupported operating system."
    exit 1

fi

"$PYTHON_BIN" --version

# ============================================================
# CREATE REQUIRED DIRECTORIES
# ============================================================

echo "[2/8] Creating project directories..."

mkdir -p \
    logs \
    backups \
    private_qr \
    test_data/private_qr

# ============================================================
# CREATE PYTHON VIRTUAL ENVIRONMENT
# ============================================================

echo "[3/8] Preparing Python environment..."

if [ ! -d ".venv" ]; then

    if [ "$OS" = "Linux" ]; then

        "$PYTHON_BIN" -m venv \
            --system-site-packages .venv

    else

        "$PYTHON_BIN" -m venv .venv

    fi

fi

VENV_PYTHON="$PROJECT_DIR/.venv/bin/python"

"$VENV_PYTHON" -m pip install --upgrade pip

# ============================================================
# INSTALL PYTHON DEPENDENCIES
# ============================================================

echo "[4/8] Installing application dependencies..."

"$VENV_PYTHON" -m pip install \
    -r requirements.txt

"$VENV_PYTHON" -m pip install \
    "pyzbar>=0.1.9,<0.2"

if [ "$OS" = "Darwin" ]; then

    "$VENV_PYTHON" -m pip install \
        opencv-python

fi

# ============================================================
# GENERATE PRIVATE CONFIGURATION
# ============================================================

echo "[5/8] Preparing private configuration..."

if [ ! -f ".env" ]; then

    "$VENV_PYTHON" - <<'PYTHON'
import secrets
from pathlib import Path

secret_key = secrets.token_hex(32)
hardware_key = secrets.token_hex(32)

content = (
    f"SECRET_KEY={secret_key}\n"
    f"HARDWARE_API_KEY={hardware_key}\n"
    "CAMERA_TYPE=DISABLED\n"
    "CAMERA_SOURCE=\n"
)

path = Path(".env")
path.write_text(content, encoding="utf-8")
path.chmod(0o600)

print("[SECURITY] Private configuration created.")
PYTHON

else

    echo "[SECURITY] Existing configuration preserved."

fi

chmod 600 .env

set -a
source "$PROJECT_DIR/.env"
set +a

if [ -z "${SECRET_KEY:-}" ] || \
   [ -z "${HARDWARE_API_KEY:-}" ]; then

    echo "[ERROR] Private configuration is incomplete."
    exit 1

fi

# ============================================================
# ISOLATED TEST CONFIGURATION
# ============================================================

source "$PROJECT_DIR/mode_env.sh" "$@"

# ============================================================
# DATABASE BACKUP AND INITIALIZATION
# ============================================================

echo "[6/8] Preparing $MODE database..."

"$VENV_PYTHON" - <<'PYTHON'
import sqlite3
from pathlib import Path
from datetime import datetime

import config

databases = [
    config.BASE_DIR / "smart_parking.db",
    config.DATABASE_PATH
]

for source in databases:

    if not source.is_file():
        continue

    timestamp = datetime.now().strftime(
        "%Y%m%d_%H%M%S_%f"
    )

    destination = (
        config.BACKUP_FOLDER
        / f"{source.stem}_{timestamp}.db"
    )

    source_conn = sqlite3.connect(
        source.resolve().as_uri() + "?mode=ro",
        uri=True
    )

    backup_conn = None

    try:

        backup_conn = sqlite3.connect(destination)

        source_conn.backup(backup_conn)

        print(f"[BACKUP] Created {destination.name}")

    finally:

        if backup_conn is not None:
            backup_conn.close()

        source_conn.close()
PYTHON

"$VENV_PYTHON" seed_data.py

# ============================================================
# PRIVATE ADMINISTRATOR SETUP
# ============================================================

echo "[7/8] Checking administrator account..."

ADMIN_COUNT=$("$VENV_PYTHON" - <<'PYTHON'
from database import get_connection

conn = get_connection()

try:

    row = conn.execute(
        """
        SELECT COUNT(*)
        FROM users u
        JOIN account_security a
            ON u.id = a.user_id
        WHERE lower(u.role) = 'admin'
        AND a.is_active = 1
        """
    ).fetchone()

    print(row[0])

finally:

    conn.close()
PYTHON
)

if [ "$ADMIN_COUNT" = "0" ]; then

    echo "Create your private administrator account."

    "$VENV_PYTHON" seed_data.py --create-admin

else

    echo "[ADMIN] Existing administrator preserved."

fi

# ============================================================
# FINAL SOFTWARE CHECKS
# ============================================================

echo "[8/8] Checking application dependencies..."

"$VENV_PYTHON" - <<'PYTHON'
import flask
import waitress
import qrcode
import cv2

from PIL import Image
from pyzbar.pyzbar import decode
from database import check_database

result = check_database()

if not result.get("healthy"):
    raise RuntimeError("Database health check failed")

print("[OK] Flask")
print("[OK] Waitress")
print("[OK] QR code library")
print("[OK] Pillow")
print("[OK] OpenCV")
print("[OK] Pyzbar")
print("[OK] SQLite database")
import config
if not config.SIMULATION_MODE:
    import RPi.GPIO
    print("[OK] Raspberry Pi GPIO library (no pins activated)")
PYTHON

"$VENV_PYTHON" -m compileall -q \
    app.py \
    config.py \
    database.py \
    models.py \
    seed_data.py \
    raspberry_pi/rpi_full_system.py

chmod +x run.sh setup.sh doctor.sh install_autostart.sh raspberry_pi/setup_mobile_cam.sh

echo ""
echo "======================================================"
echo "          PARKSPHERE SETUP COMPLETED"
echo "======================================================"
echo "Start application : bash run.sh $*"
echo "Web application   : $SERVER_URL"
echo "Mode              : $MODE"
echo "Physical GPIO     : not activated by setup"
echo "======================================================"
