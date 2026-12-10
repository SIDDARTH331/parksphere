
#!/usr/bin/env python3

# ParkSphere - Software Test Controller

import sys
import time
import json
import math
import logging
import threading
import urllib.request
import urllib.error

from pathlib import Path

# Import centralized project configuration
sys.path.insert(
    0, str(Path(__file__).resolve().parents[1])
)

import config

SERVER_URL = config.SERVER_URL.rstrip("/")
CAMERA_SOURCE = config.CAMERA_SOURCE
HARDWARE_API_KEY = config.HARDWARE_API_KEY

SENSOR_THRESHOLD = config.SENSOR_THRESHOLD_CM
SENSOR_INTERVAL = config.SENSOR_INTERVAL
REQUEST_TIMEOUT = config.REQUEST_TIMEOUT

# Preserve existing GPIO assignments
# No GPIO outputs are activated in this test version.

ENTRY_SERVO_PIN = 18
EXIT_SERVO_PIN = 13

SENSORS = [
    {"slot": "A1", "trig": 23, "echo": 24},
    {"slot": "A2", "trig": 25, "echo": 8},
    {"slot": "A3", "trig": 7, "echo": 1},
    {"slot": "A4", "trig": 12, "echo": 16}
]

STOP_EVENT = threading.Event()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s"
)

# ==========================================
# BACKEND COMMUNICATION
# ==========================================

def api_request(path, payload=None):

    headers = {
        "X-Hardware-Key": HARDWARE_API_KEY,
        "Content-Type": "application/json",
        "User-Agent": "ParkSphere-Controller/2.0"
    }

    body = None

    if payload is not None:
        body = json.dumps(payload).encode("utf-8")

    req = urllib.request.Request(
        SERVER_URL + path,
        data=body,
        headers=headers
    )

    try:
        with urllib.request.urlopen(
            req, timeout=REQUEST_TIMEOUT
        ) as response:

            return json.loads(
                response.read().decode("utf-8")
            )

    except urllib.error.HTTPError as error:

        try:
            return json.loads(
                error.read().decode("utf-8")
            )
        except Exception:
            return {
                "success": False,
                "message": f"HTTP error {error.code}"
            }

    except Exception as error:

        logging.warning(
            "Backend connection failed: %s",
            error
        )

        return None


# ==========================================
# SOFTWARE AUTHORIZATION
# ==========================================

def authorization_test(pass_type, duration):

    logging.info(
        "[TEST] %s authorization received for %s seconds",
        pass_type,
        duration
    )

    if not STOP_EVENT.wait(duration):

        logging.info(
            "[TEST] %s authorization expired",
            pass_type
        )


# ==========================================
# SIMULATED SENSOR TELEMETRY
# ==========================================

def ultrasonic_sensors_worker():

    logging.info("Simulated sensor monitor started")

    simulation_file = (
        Path(__file__).resolve().parents[1]
        / "simulation_sensors.json"
    )

    previous_status = {}
    stable_count = {}

    while not STOP_EVENT.is_set():

        sensor_data = {}

        try:

            readings = json.loads(
                simulation_file.read_text()
            )

            for sensor in SENSORS:

                slot = sensor["slot"]

                try:
                    distance = float(readings.get(slot))
                except (TypeError, ValueError):
                    stable_count[slot] = 0
                    continue

                if (
                    not math.isfinite(distance)
                    or not 2 <= distance <= 400
                ):
                    stable_count[slot] = 0
                    continue

                status = (
                    "Occupied"
                    if distance <= SENSOR_THRESHOLD
                    else "Available"
                )

                if previous_status.get(slot) == status:

                    stable_count[slot] = (
                        stable_count.get(slot, 0) + 1
                    )

                else:

                    previous_status[slot] = status
                    stable_count[slot] = 1

                # Require three consecutive readings
                if stable_count[slot] >= 3:

                    sensor_data[slot] = {
                        "distance_cm": distance,
                        "status": status
                    }

            if sensor_data:

                result = api_request(
                    "/api/sensors/update",
                    {"slots": sensor_data}
                )

                if result and result.get("success"):

                    logging.info(
                        "Simulated sensor readings synchronized"
                    )

        except Exception as error:

            stable_count.clear()

            logging.warning(
                "Simulation readings unavailable: %s",
                error
            )

        STOP_EVENT.wait(SENSOR_INTERVAL)


# ==========================================
# SINGLE CAMERA QR SCANNER
# ==========================================

def camera_qr_worker():

    try:

        import cv2
        from pyzbar.pyzbar import decode

    except ImportError:

        logging.error(
            "OpenCV or Pyzbar is unavailable"
        )

        return

    source = (
        int(CAMERA_SOURCE)
        if str(CAMERA_SOURCE).isdigit()
        else CAMERA_SOURCE
    )

    last_scans = {}

    while not STOP_EVENT.is_set():

        cap = None

        try:

            cap = cv2.VideoCapture(source)

            if not cap.isOpened():

                logging.warning(
                    "Camera unavailable. Retrying..."
                )

            else:

                logging.info("Camera connected")

                failures = 0

                while not STOP_EVENT.is_set():

                    ret, frame = cap.read()

                    if not ret:

                        failures += 1

                        if failures >= 10:
                            break

                        STOP_EVENT.wait(0.2)
                        continue

                    failures = 0

                    for barcode in decode(frame):

                        if barcode.type != "QRCODE":
                            continue

                        try:

                            qr_text = barcode.data.decode(
                                "utf-8"
                            )

                        except UnicodeDecodeError:
                            continue

                        now = time.monotonic()

                        last_scans = {
                            key: value
                            for key, value in last_scans.items()
                            if now - value < 7
                        }

                        if qr_text in last_scans:
                            continue

                        last_scans[qr_text] = now

                        result = api_request(
                            "/api/rpi/camera-scan",
                            {"qr_data": qr_text}
                        )

                        if not result:
                            continue

                        if not result.get("verified"):

                            logging.warning(
                                "QR verification rejected"
                            )

                            continue

                        pass_type = result.get("pass_type")

                        if pass_type not in ("ENTRY", "EXIT"):
                            continue

                        duration = (
                            60 if pass_type == "EXIT" else 5
                        )

                        threading.Thread(
                            target=authorization_test,
                            args=(pass_type, duration),
                            daemon=True
                        ).start()

                    STOP_EVENT.wait(0.05)

        except Exception as error:

            logging.warning(
                "Camera processing error: %s",
                type(error).__name__
            )

        finally:

            if cap is not None:
                cap.release()

        STOP_EVENT.wait(3)


# ==========================================
# MAIN PROGRAM
# ==========================================

def main():

    print("=" * 55)
    print("PARKSPHERE - SOFTWARE TEST CONTROLLER")
    print("=" * 55)
    print(f"Backend: {SERVER_URL}")
    print(f"Detection threshold: {SENSOR_THRESHOLD} cm")
    print("Physical GPIO outputs: DISABLED")
    print("=" * 55)

    if not config.SIMULATION_MODE:

        logging.error(
            "Enable SIMULATION_MODE for software testing"
        )

        return 1

    if not HARDWARE_API_KEY:

        logging.error(
            "Hardware API key is missing"
        )

        return 1

    workers = [
        threading.Thread(
            target=ultrasonic_sensors_worker,
            daemon=True
        ),
        threading.Thread(
            target=camera_qr_worker,
            daemon=True
        )
    ]

    for worker in workers:
        worker.start()

    try:

        while not STOP_EVENT.wait(1):

            if not all(w.is_alive() for w in workers):

                logging.error(
                    "A controller worker has stopped"
                )

                return 1

    except KeyboardInterrupt:

        logging.info("Controller stopping")

    finally:

        STOP_EVENT.set()

        for worker in workers:
            worker.join(timeout=3)

    return 0


if __name__ == "__main__":
    sys.exit(main())
