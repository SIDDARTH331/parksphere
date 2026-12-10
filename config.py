
import os
from pathlib import Path

# Project directory
BASE_DIR = Path(__file__).resolve().parent

# Local network server configuration
HOST = os.getenv("HOST", "0.0.0.0")
PORT = int(os.getenv("PORT", "5001"))
DEBUG = False

# Internal hardware communication
SERVER_URL = os.getenv(
    "SERVER_URL", f"http://127.0.0.1:{PORT}"
)

# Database configuration
DATABASE_PATH = BASE_DIR / "smart_parking.db"

# QR code storage
QR_FOLDER = BASE_DIR / "static" / "qr_codes"

# Hardware configuration
SENSOR_THRESHOLD_CM = 15.0
SENSOR_INTERVAL = 2.0
GATE_POLL_INTERVAL = 1.0

# Hardware connection timeout
REQUEST_TIMEOUT = 3
HARDWARE_OFFLINE_TIMEOUT = 10

# Camera configuration
CAMERA_SOURCE = os.getenv("CAMERA_SOURCE", "0")

# Dashboard refresh interval (milliseconds)
DASHBOARD_REFRESH_MS = 2000

# Application mode
SIMULATION_MODE = os.getenv(
    "SIMULATION_MODE", "false"
).lower() == "true"

# Hardware API authentication
HARDWARE_API_KEY = os.getenv("HARDWARE_API_KEY", "")



