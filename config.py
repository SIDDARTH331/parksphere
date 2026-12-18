
# ============================================================
# PARKSPHERE - CENTRAL APPLICATION CONFIGURATION
# Raspberry Pi 3B | SQLite | Local Network
# ============================================================

import os
from pathlib import Path


# ============================================================
# PROJECT DIRECTORY
# ============================================================

BASE_DIR = Path(__file__).resolve().parent


# ============================================================
# SERVER CONFIGURATION
# ============================================================

HOST = os.getenv("HOST", "127.0.0.1")

PORT = int(os.getenv("PORT", "5001"))

DEBUG = False

SERVER_THREADS = 4

SERVER_URL = os.getenv(
    "SERVER_URL",
    f"http://127.0.0.1:{PORT}"
)


# ============================================================
# APPLICATION SECURITY
# ============================================================

SECRET_KEY = os.getenv("SECRET_KEY", "")

HARDWARE_API_KEY = os.getenv(
    "HARDWARE_API_KEY", ""
)

SESSION_TIMEOUT_MINUTES = 60

MIN_PASSWORD_LENGTH = 12

MAX_PASSWORD_LENGTH = 128


# ============================================================
# DATABASE CONFIGURATION
# ============================================================

DATABASE_PATH = Path(
    os.getenv(
        "DATABASE_PATH",
        str(BASE_DIR / "smart_parking.db")
    )
).expanduser().resolve()

DATABASE_TIMEOUT = 30

BACKUP_FOLDER = BASE_DIR / "backups"


# ============================================================
# PRIVATE QR STORAGE
# ============================================================

QR_FOLDER = Path(
    os.getenv(
        "QR_FOLDER",
        str(BASE_DIR / "private_qr")
    )
).expanduser().resolve()


# ============================================================
# RASPBERRY PI SENSOR CONFIGURATION
# ============================================================

MONITORED_SLOTS = (
    "A1",
    "A2",
    "A3",
    "A4"
)

SENSOR_THRESHOLD_CM = 5.0

SENSOR_INTERVAL = 2.0

SENSOR_MIN_DISTANCE_CM = 2.0

SENSOR_MAX_DISTANCE_CM = 400.0

SENSOR_STABLE_READINGS = 3

# BCM numbering; physical header positions are documented in HARDWARE_GUIDE.md.
SENSOR_PINS = {"A1": (17, 27), "A2": (22, 23), "A3": (24, 25), "A4": (5, 6)}
SERVO_PINS = {"ENTRY": 18, "EXIT": 19}
SERVO_OPEN_SECONDS = 5
SERVO_CLOSED_DUTY = 2.5
SERVO_OPEN_DUTY = 7.5

HARDWARE_OFFLINE_TIMEOUT = 10

REQUEST_TIMEOUT = 3


# ============================================================
# SOFTWARE AUTHORIZATION CONFIGURATION
# ============================================================

ENTRY_AUTHORIZATION_SECONDS = 5

EXIT_AUTHORIZATION_SECONDS = 60

GATE_POLL_INTERVAL = 1.0


# ============================================================
# SINGLE IP WEBCAM CAMERA
# ============================================================

CAMERA_SOURCE = os.getenv(
    "CAMERA_SOURCE", ""
)

CAMERA_TYPE = os.getenv("CAMERA_TYPE", "DISABLED").upper()
CAMERA_RETRY_INTERVAL = 5

QR_SCAN_COOLDOWN = 7


# ============================================================
# DASHBOARD CONFIGURATION
# ============================================================

DASHBOARD_REFRESH_MS = 2000

TIMEZONE = "Asia/Kolkata"

CURRENCY = "INR"

APPLICATION_NAME = "ParkSphere"


# ============================================================
# BOOKING CONFIGURATION
# ============================================================

DEFAULT_HOURLY_RATE = 30.0

MIN_BOOKING_HOURS = 1

MAX_BOOKING_HOURS = 24

DEFAULT_BOOKING_HOURS = 2


# ============================================================
# PAYMENT CONFIGURATION
# Academic demonstration only
# ============================================================

PAYMENT_MODE = "DEMO"

DEFAULT_PLATFORM_FEE_PERCENT = 0.0


# ============================================================
# SITE SHARING CONFIGURATION
# ============================================================

SITE_SHARING_ENABLED = True

SITE_REQUEST_TYPES = (
    "LAND_LEASE",
    "EXISTING_STATION"
)

SITE_REQUEST_STATUSES = (
    "PENDING",
    "APPROVED",
    "REJECTED",
    "WITHDRAWN"
)


# ============================================================
# APPLICATION MODE
# ============================================================

SIMULATION_MODE = os.getenv(
    "SIMULATION_MODE", "true"
).strip().lower() == "true"

SENSOR_SOURCE = "SIMULATION" if SIMULATION_MODE else "RASPBERRY_PI"

SIMULATION_SENSOR_FILE = (
    BASE_DIR / "simulation_sensors.json"
)


# ============================================================
# LOG FILES
# ============================================================

LOG_FOLDER = BASE_DIR / "logs"

SERVER_LOG = LOG_FOLDER / "server.log"

CONTROLLER_LOG = LOG_FOLDER / "controller.log"


# ============================================================
# CONFIGURATION VALIDATION
# ============================================================

def validate_config():

    if not 1 <= PORT <= 65535:

        raise ValueError("Invalid server port.")

    if not (
        SENSOR_MIN_DISTANCE_CM
        <= SENSOR_THRESHOLD_CM
        <= SENSOR_MAX_DISTANCE_CM
    ):

        raise ValueError("Invalid sensor threshold.")

    if SENSOR_INTERVAL <= 0:

        raise ValueError("Invalid sensor interval.")

    if SENSOR_STABLE_READINGS < 1:

        raise ValueError("Invalid stable reading count.")

    if HARDWARE_OFFLINE_TIMEOUT <= SENSOR_INTERVAL:

        raise ValueError("Invalid hardware timeout.")

    return True


validate_config()


# ============================================================
# END OF PARKSPHERE CONFIGURATION
# ============================================================

WELCOME_BONUS_PAISE = 50000
