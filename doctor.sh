
#!/bin/bash

# ============================================================
# PARKSPHERE - AUTOMATIC SYSTEM DIAGNOSTICS
# macOS | Raspberry Pi OS | Linux
# ============================================================

set -uo pipefail

cd "$(dirname "$0")"

PROJECT_DIR="$(pwd)"

echo "======================================================"
echo "             PARKSPHERE SYSTEM DOCTOR"
echo "======================================================"

# ============================================================
# ENVIRONMENT CHECK
# ============================================================

if [ ! -f ".env" ]; then

    echo "[FAIL] Private configuration missing."
    echo "Run bash setup.sh first."
    exit 1

fi

set -a
source "$PROJECT_DIR/.env"
set +a

source "$PROJECT_DIR/mode_env.sh" "$@"

if [ "$(uname -s)" = "Darwin" ]; then

    if command -v brew >/dev/null 2>&1; then

        export DYLD_FALLBACK_LIBRARY_PATH="$(brew --prefix)/lib:${DYLD_FALLBACK_LIBRARY_PATH:-}"

    fi

fi

# ============================================================
# PYTHON ENVIRONMENT
# ============================================================

if [ -x ".venv/bin/python" ]; then

    PYTHON_BIN="$PROJECT_DIR/.venv/bin/python"

elif [ -x "venv/bin/python" ]; then

    PYTHON_BIN="$PROJECT_DIR/venv/bin/python"

else

    echo "[FAIL] Python environment missing."
    exit 1

fi

# ============================================================
# AUTOMATIC DIAGNOSTICS
# ============================================================

"$PYTHON_BIN" - <<'PYTHON'

import os
import sys
import ast
import json
import math
import sqlite3
import platform
import importlib
import urllib.request

from pathlib import Path
from urllib.parse import urlsplit

passed = 0
failed = 0
warnings = 0


def report(status, message):

    global passed, failed, warnings

    if status == "OK":
        passed += 1

    elif status == "FAIL":
        failed += 1

    else:
        warnings += 1

    print(f"[{status}] {message}")


# ============================================================
# SYSTEM INFORMATION
# ============================================================

print("\n--- SYSTEM INFORMATION ---")

print("OS:", platform.system())
print("Architecture:", platform.machine())
print("Python:", platform.python_version())

report("OK", "Python environment available")


# ============================================================
# PROJECT FILES
# ============================================================

print("\n--- PROJECT FILES ---")

required_files = [

    "app.py",
    "config.py",
    "database.py",
    "models.py",
    "schema.sql",
    "seed_data.py",
    "requirements.txt",
    "run.sh",
    "setup.sh",
    "simulation_sensors.json",
    "raspberry_pi/rpi_full_system.py",
    "static/css/style.css",
    "static/js/script.js"

]

for filename in required_files:

    path = Path(filename)

    if not path.is_file():

        report("FAIL", f"Missing: {filename}")
        continue

    if path.suffix == ".py":

        try:

            ast.parse(
                path.read_text(encoding="utf-8")
            )

        except (SyntaxError, OSError):

            report("FAIL", f"Invalid Python file: {filename}")
            continue

    report("OK", filename)


# ============================================================
# HTML TEMPLATES
# ============================================================

print("\n--- HTML TEMPLATES ---")

templates = [

    "customer-care.html",
    "dashboard.html",
    "exit.html",
    "history.html",
    "home.html",
    "index.html",
    "login.html",
    "logout.html",
    "parking.html",
    "payment.html",
    "qr.html",
    "reports.html",
    "scan.html",
    "settings.html",
    "slotbooking.html",
    "register.html",
    "list_space.html",
    "my_requests.html",
    "admin_requests.html",
    "find_parking.html"

]

template_count = 0

for name in templates:

    if (Path("templates") / name).is_file():

        template_count += 1

    else:

        report("FAIL", f"Missing template: {name}")

if template_count == len(templates):

    report("OK", "All 20 HTML templates available")

else:

    print(f"Templates found: {template_count}/20")


# ============================================================
# DEPENDENCIES
# ============================================================

print("\n--- PYTHON DEPENDENCIES ---")

dependencies = {

    "flask": "Flask",
    "waitress": "Waitress",
    "qrcode": "QR code library",
    "PIL": "Pillow",
    "cv2": "OpenCV",
    "numpy": "NumPy",
    "pyzbar.pyzbar": "Pyzbar and ZBar",
    "werkzeug": "Werkzeug"

}

for module, name in dependencies.items():

    try:

        importlib.import_module(module)

        report("OK", name)

    except Exception as error:

        report(
            "FAIL",
            f"{name}: {type(error).__name__}"
        )


# ============================================================
# SECURITY CONFIGURATION
# ============================================================

print("\n--- SECURITY CONFIGURATION ---")

for key in ("SECRET_KEY", "HARDWARE_API_KEY"):

    if len(os.getenv(key, "")) >= 32:

        report("OK", f"{key} configured")

    else:

        report("FAIL", f"{key} missing or too short")

permissions = Path(".env").stat().st_mode & 0o777

if permissions & 0o077:

    report("FAIL", ".env permissions are too broad")

else:

    report("OK", "Private configuration permissions")


# ============================================================
# CENTRAL CONFIGURATION
# ============================================================

print("\n--- APPLICATION CONFIGURATION ---")

config = None

try:

    import config

    report("OK", "Central configuration loaded")

    print("Server port:", config.PORT)
    print("Threshold:", config.SENSOR_THRESHOLD_CM, "cm")
    print("Payment mode:", config.PAYMENT_MODE)

    if config.SIMULATION_MODE:

        report("OK", "Software simulation enabled")

    else:

        report("OK", "Physical Raspberry Pi mode selected")
        try:
            import RPi.GPIO
            report("OK", "GPIO library available (pins not activated)")
        except (ImportError, RuntimeError):
            report("FAIL", "GPIO library unavailable")

except Exception as error:

    report(
        "FAIL",
        f"Configuration error: {type(error).__name__}"
    )


# ============================================================
# DATABASE CHECK - READ ONLY
# ============================================================

print("\n--- DATABASE ---")

database_path = Path(
    os.environ["DATABASE_PATH"]
).resolve()

if not database_path.is_file():

    report("FAIL", "Test database missing")

else:

    conn = None

    try:

        conn = sqlite3.connect(
            database_path.as_uri() + "?mode=ro",
            uri=True,
            timeout=5
        )

        result = conn.execute(
            "PRAGMA quick_check"
        ).fetchone()[0]

        if result == "ok":

            report("OK", "SQLite integrity check")

        else:

            report("FAIL", "SQLite integrity problem")

        tables = {

            row[0]

            for row in conn.execute(
                """
                SELECT name FROM sqlite_master
                WHERE type = 'table'
                """
            )
        }

        required_tables = {

            "users",
            "account_security",
            "parking_slots",
            "bookings",
            "payments",
            "booking_passes",
            "booking_lifecycle",
            "booking_details",
            "slot_sensor_state",
            "site_requests",
            "site_request_history",
            "prototype_station",
            "admin_audit_logs",
            "system_settings"

        }

        missing = required_tables - tables

        if missing:

            for table in sorted(missing):

                report("FAIL", f"Missing table: {table}")

        else:

            report("OK", "Required database tables")

        if {"users", "account_security"} <= tables:

            admin_count = conn.execute(
                """
                SELECT COUNT(*)
                FROM users u
                JOIN account_security a
                    ON u.id = a.user_id
                WHERE lower(u.role) = 'admin'
                AND a.is_active = 1
                """
            ).fetchone()[0]

            if admin_count > 0:

                report("OK", "Private administrator available")

            else:

                report("FAIL", "No active administrator")

        if "parking_slots" in tables:

            slots = {

                row[0]

                for row in conn.execute(
                    "SELECT slot_number FROM parking_slots"
                )
            }

            if {"A1", "A2", "A3", "A4"} <= slots:

                report("OK", "All four prototype slots available")

            else:

                report("FAIL", "Prototype slots missing")

    except sqlite3.Error:

        report("FAIL", "Database query failed")

    finally:

        if conn is not None:

            conn.close()


# ============================================================
# SIMULATED SENSOR DATA
# ============================================================

if config is not None and config.SIMULATION_MODE:
    print("\n--- SENSOR SIMULATION ---")

    try:

        readings = json.loads(
            Path("simulation_sensors.json").read_text(
                encoding="utf-8"
            )
        )

        for slot in ("A1", "A2", "A3", "A4"):

            raw = readings.get(slot)

            if isinstance(raw, bool):

                report("FAIL", f"{slot}: Invalid reading")
                continue

            distance = float(raw)

            if math.isfinite(distance) and 2 <= distance <= 400:

                report("OK", f"{slot}: {distance} cm")

            else:

                report("FAIL", f"{slot}: Invalid distance")

    except (OSError, ValueError, TypeError, AttributeError):

        report("FAIL", "Invalid simulation sensor file")


else:
    report("WARN", "Physical distances require live sensor testing")

# ============================================================
# CAMERA CONFIGURATION
# ============================================================

print("\n--- CAMERA CONFIGURATION ---")

camera_source = os.getenv("CAMERA_SOURCE", "")

if os.getenv("CAMERA_TYPE", "DISABLED").upper() == "DISABLED":
    report("OK", "Camera disabled")
elif urlsplit(camera_source).scheme in ("http", "https") and urlsplit(camera_source).hostname:
    report("OK", "IP Webcam URL configured")
else:
    report("FAIL", "External camera URL required")

report("WARN", "Actual camera connectivity not tested")


# ============================================================
# SERVER CONNECTIVITY
# ============================================================

print("\n--- SERVER CONNECTIVITY ---")

try:

    client = urllib.request.build_opener(
        urllib.request.ProxyHandler({})
    )

    with client.open(
        os.environ["SERVER_URL"] + "/login",
        timeout=3
    ) as response:

        if response.status == 200:

            report("OK", "Local login page responding")

        else:

            report("WARN", "Unexpected server response")

except Exception:

    report(
        "WARN",
        "Server not responding. It may not be running."
    )


# ============================================================
# FINAL DIAGNOSTIC SUMMARY
# ============================================================

print("\n" + "=" * 54)
print("PARKSPHERE DIAGNOSTIC SUMMARY")
print("=" * 54)

print("Passed   :", passed)
print("Failed   :", failed)
print("Warnings :", warnings)

if failed:

    print("\nRESULT: ISSUES REQUIRE ATTENTION")
    sys.exit(1)

else:

    print("\nRESULT: STATIC CHECKS PASSED")
    print("Full application testing is still required.")
    sys.exit(0)

PYTHON

RESULT=$?

echo ""
echo "======================================================"
echo "Diagnostic check completed."
echo "Server logs: logs/server.log"
echo "Controller logs: logs/controller_console.log"
echo "======================================================"

exit "$RESULT"
