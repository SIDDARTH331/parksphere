
#!/usr/bin/env python3

# ============================================================
# PARKSPHERE - SOFTWARE TEST CONTROLLER
# Raspberry Pi 3B | Single Camera | Simulated Sensor Telemetry
# ============================================================

import sys
import time
import json
import math
import re
import logging
import threading
import urllib.request
import urllib.error

from pathlib import Path
from urllib.parse import urlsplit

sys.path.insert(
    0, str(Path(__file__).resolve().parents[1])
)

import config


SERVER_URL = config.SERVER_URL.rstrip("/")
CAMERA_SOURCE = config.CAMERA_SOURCE
HARDWARE_API_KEY = config.HARDWARE_API_KEY

STOP_EVENT = threading.Event()

QR_PATTERN = re.compile(
    r"SMART-PARK:TYPE=(ENTRY|EXIT):"
    r"ID=(\d{1,12}):"
    r"TOKEN=([a-f0-9]{64})"
)


# ============================================================
# LOGGING
# ============================================================

def setup_logging():

    config.LOG_FOLDER.mkdir(
        parents=True,
        exist_ok=True
    )

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        handlers=[
            logging.StreamHandler(),
            logging.FileHandler(
                config.CONTROLLER_LOG,
                encoding="utf-8"
            )
        ]
    )


# ============================================================
# LOCAL BACKEND COMMUNICATION
# ============================================================

class NoRedirect(urllib.request.HTTPRedirectHandler):

    def redirect_request(self, *args, **kwargs):

        return None


HTTP_CLIENT = urllib.request.build_opener(
    urllib.request.ProxyHandler({}),
    NoRedirect()
)


def api_request(path, payload=None):

    headers = {
        "X-Hardware-Key": HARDWARE_API_KEY,
        "Content-Type": "application/json",
        "Accept": "application/json",
        "User-Agent": "ParkSphere-Controller/3.0"
    }

    body = None

    if payload is not None:

        body = json.dumps(
            payload,
            allow_nan=False
        ).encode("utf-8")

    req = urllib.request.Request(
        SERVER_URL + path,
        data=body,
        headers=headers
    )

    try:

        with HTTP_CLIENT.open(
            req,
            timeout=config.REQUEST_TIMEOUT
        ) as response:

            result = json.loads(
                response.read().decode("utf-8")
            )

            return result if isinstance(result, dict) else None

    except urllib.error.HTTPError as error:

        logging.warning(
            "Backend rejected request: HTTP %s",
            error.code
        )

        return {
            "success": False,
            "verified": False,
            "http_status": error.code
        }

    except (
        urllib.error.URLError,
        TimeoutError,
        OSError,
        ValueError
    ):

        logging.warning(
            "Local backend unavailable"
        )

        return None


# ============================================================
# SOFTWARE AUTHORIZATION MONITOR
# No physical GPIO outputs are activated.
# ============================================================

def authorization_test(pass_type, duration, booking_id):

    logging.info(
        "[SIMULATION] %s QR accepted | Booking %s | %s seconds",
        pass_type,
        booking_id,
        duration
    )

    if not STOP_EVENT.wait(duration):

        logging.info(
            "[SIMULATION] %s authorization window ended",
            pass_type
        )


# ============================================================
# SIMULATED PARKING SENSOR MONITOR
# ============================================================

def ultrasonic_sensors_worker():

    logging.info(
        "Simulated parking sensor monitor started"
    )

    previous_status = {}
    stable_count = {}

    connection_ok = None

    while not STOP_EVENT.is_set():

        sensor_data = {}

        try:

            readings = json.loads(
                config.SIMULATION_SENSOR_FILE.read_text(
                    encoding="utf-8"
                )
            )

            if not isinstance(readings, dict):

                raise ValueError(
                    "Invalid simulation file format"
                )

            for slot in config.MONITORED_SLOTS:

                raw_distance = readings.get(slot)

                try:

                    if isinstance(raw_distance, bool):

                        raise ValueError()

                    distance = float(raw_distance)

                except (TypeError, ValueError):

                    stable_count[slot] = 0

                    previous_status.pop(slot, None)

                    continue

                if (
                    not math.isfinite(distance)
                    or not (
                        config.SENSOR_MIN_DISTANCE_CM
                        <= distance
                        <= config.SENSOR_MAX_DISTANCE_CM
                    )
                ):

                    stable_count[slot] = 0

                    previous_status.pop(slot, None)

                    continue

                status = (
                    "Occupied"
                    if distance <= config.SENSOR_THRESHOLD_CM
                    else "Available"
                )

                if previous_status.get(slot) == status:

                    stable_count[slot] = min(
                        stable_count.get(slot, 0) + 1,
                        config.SENSOR_STABLE_READINGS
                    )

                else:

                    previous_status[slot] = status

                    stable_count[slot] = 1

                if (
                    stable_count[slot]
                    >= config.SENSOR_STABLE_READINGS
                ):

                    sensor_data[slot] = {
                        "distance_cm": round(distance, 2),
                        "status": status
                    }

            if sensor_data:

                result = api_request(
                    "/api/sensors/update",
                    {
                        "slots": sensor_data,
                        "source": "SIMULATION"
                    }
                )

                connected = bool(
                    result and result.get("success")
                )

                if connected != connection_ok:

                    if connected:

                        logging.info(
                            "Sensor telemetry synchronized"
                        )

                    else:

                        logging.warning(
                            "Sensor synchronization unavailable"
                        )

                    connection_ok = connected

        except (OSError, ValueError, TypeError):

            stable_count.clear()

            previous_status.clear()

            logging.warning(
                "Simulation sensor data unavailable or invalid"
            )

        STOP_EVENT.wait(
            config.SENSOR_INTERVAL
        )


# ============================================================
# SINGLE IP WEBCAM QR SCANNER
# ============================================================

def camera_qr_worker():

    try:

        import cv2
        from pyzbar.pyzbar import decode

    except (ImportError, OSError):

        logging.error(
            "OpenCV, Pyzbar or ZBar is unavailable"
        )

        return

    source = CAMERA_SOURCE
    if config.CAMERA_TYPE != 'IP_WEBCAM' or urlsplit(source).scheme not in ('http','https') or not urlsplit(source).hostname:
        logging.warning('External IP Webcam URL required; scanner disabled')
        return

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

                logging.info(
                    "Single QR camera connected"
                )

                failures = 0

                while not STOP_EVENT.is_set():

                    ret, frame = cap.read()

                    if not ret:

                        failures += 1

                        if failures >= 10:

                            logging.warning(
                                "Camera connection interrupted"
                            )

                            break

                        STOP_EVENT.wait(0.2)

                        continue

                    failures = 0

                    now = time.monotonic()

                    last_scans = {
                        key: value
                        for key, value in last_scans.items()
                        if (
                            now - value
                            < config.QR_SCAN_COOLDOWN
                        )
                    }

                    for barcode in decode(frame):

                        if STOP_EVENT.is_set():

                            break

                        if barcode.type != "QRCODE":

                            continue

                        try:

                            qr_text = barcode.data.decode(
                                "utf-8"
                            ).strip()

                        except UnicodeDecodeError:

                            continue

                        match = QR_PATTERN.fullmatch(
                            qr_text
                        )

                        if not match:

                            continue

                        if qr_text in last_scans:

                            continue

                        last_scans[qr_text] = (
                            time.monotonic()
                        )

                        result = api_request(
                            "/api/rpi/camera-scan",
                            {
                                "qr_data": qr_text,
                                "method": "RPI_CAMERA"
                            }
                        )

                        if not result:

                            continue

                        if not (
                            result.get("success") is True
                            and result.get("verified") is True
                            and result.get("test_mode") is True
                        ):

                            logging.warning(
                                "QR verification rejected"
                            )

                            continue

                        pass_type = result.get(
                            "pass_type"
                        )

                        booking_id = result.get(
                            "booking_id"
                        )

                        if (
                            pass_type != match.group(1)
                            or booking_id != int(match.group(2))
                        ):

                            logging.warning(
                                "Invalid authorization response"
                            )

                            continue

                        expected_duration = (
                            config.EXIT_AUTHORIZATION_SECONDS
                            if pass_type == "EXIT"
                            else config.ENTRY_AUTHORIZATION_SECONDS
                        )

                        duration = result.get(
                            "authorization_duration"
                        )

                        if duration != expected_duration:

                            logging.warning(
                                "Authorization duration mismatch"
                            )

                            continue

                        threading.Thread(
                            target=authorization_test,
                            args=(
                                pass_type,
                                duration,
                                booking_id
                            ),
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

        STOP_EVENT.wait(
            config.CAMERA_RETRY_INTERVAL
        )


# ============================================================
# STARTUP VALIDATION
# ============================================================

def validate_startup():

    if not config.SIMULATION_MODE:

        logging.error(
            "SIMULATION_MODE must be enabled"
        )

        return False

    if not HARDWARE_API_KEY:

        logging.error(
            "Hardware API key is missing"
        )

        return False

    url = urlsplit(SERVER_URL)

    if (
        url.scheme != "http"
        or url.hostname != "127.0.0.1"
        or url.username
        or url.password
        or url.query
        or url.fragment
        or url.path not in ("", "/")
    ):

        logging.error(
            "Controller requires a local backend URL"
        )

        return False

    if not config.SIMULATION_SENSOR_FILE.is_file():

        logging.error(
            "simulation_sensors.json is missing"
        )

        return False

    if config.DATABASE_PATH == (
        config.BASE_DIR / "smart_parking.db"
    ).resolve():

        logging.error(
            "Use a separate test database for simulation"
        )

        return False

    return True


# ============================================================
# MAIN PROGRAM
# ============================================================

def main():

    setup_logging()

    print("=" * 55)
    print("PARKSPHERE - SOFTWARE TEST CONTROLLER")
    print("=" * 55)
    print(f"Backend: {SERVER_URL}")
    print(f"Threshold: {config.SENSOR_THRESHOLD_CM} cm")
    print("Mode: SOFTWARE SIMULATION")
    print("Physical GPIO outputs: DISABLED")
    print("=" * 55)

    if not validate_startup():

        return 1

    workers = [

        threading.Thread(name="SensorMonitor", target=ultrasonic_sensors_worker, daemon=True)
    ]
    if config.CAMERA_TYPE == 'IP_WEBCAM' and urlsplit(CAMERA_SOURCE).scheme in ('http','https') and urlsplit(CAMERA_SOURCE).hostname:
        workers.append(threading.Thread(name="QRScanner",target=camera_qr_worker,daemon=True))
    elif config.CAMERA_TYPE != 'DISABLED':
        logging.warning('Camera configuration unsupported or incomplete; scanner disabled')

    for worker in workers:

        worker.start()

    exit_code = 0

    try:

        while not STOP_EVENT.wait(1):

            if not workers[0].is_alive():

                logging.error(
                    "A controller worker has stopped"
                )

                exit_code = 1

                break

    except KeyboardInterrupt:

        logging.info(
            "Controller shutdown requested"
        )

    finally:

        STOP_EVENT.set()

        for worker in workers:

            worker.join(timeout=3)

        logging.info(
            "Controller shutdown completed"
        )

    return exit_code


if __name__ == "__main__":

    sys.exit(main())


# ============================================================
# END OF PARKSPHERE SOFTWARE TEST CONTROLLER
# ============================================================
