#!/usr/bin/env python3
"""ParkSphere combined sensor monitor and dedicated IP Webcam QR controller."""
import json
import logging
import math
import re
import signal
import sys
import threading
import time
import urllib.request
import urllib.error
from pathlib import Path
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config

STOP_EVENT = threading.Event()
QR_PATTERN = re.compile(r"SMART-PARK:TYPE=(ENTRY|EXIT):ID=(\d{1,12}):TOKEN=([a-f0-9]{64})")
CAMERA_STATE = {"last_frame": None}
CAMERA_LOCK = threading.Lock()


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


HTTP_CLIENT = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())


def api_request(path, payload):
    request = urllib.request.Request(
        config.SERVER_URL.rstrip("/") + path,
        data=json.dumps(payload, allow_nan=False).encode(),
        headers={"X-Hardware-Key": config.HARDWARE_API_KEY,
                 "Content-Type": "application/json", "Accept": "application/json"},
        method="POST")
    try:
        with HTTP_CLIENT.open(request, timeout=config.REQUEST_TIMEOUT) as response:
            result = json.load(response)
            return result if isinstance(result, dict) else {}
    except (urllib.error.URLError, OSError, ValueError):
        return {}


class SensorFilter:
    """Require consecutive valid observations. Never treat timeout as empty."""
    def __init__(self):
        self.previous = {}
        self.count = {}

    def update(self, readings):
        result = {}
        for slot in config.MONITORED_SLOTS:
            try:
                raw = readings.get(slot)
                if isinstance(raw, bool):
                    raise ValueError()
                distance = float(raw)
                if not math.isfinite(distance) or not config.SENSOR_MIN_DISTANCE_CM <= distance <= config.SENSOR_MAX_DISTANCE_CM:
                    raise ValueError()
            except (TypeError, ValueError):
                self.previous.pop(slot, None)
                self.count.pop(slot, None)
                result[slot] = {"distance_cm": None, "status": "Unknown"}
                continue
            status = "Occupied" if distance <= config.SENSOR_THRESHOLD_CM else "Available"
            self.count[slot] = min(self.count.get(slot, 0) + 1, config.SENSOR_STABLE_READINGS) if self.previous.get(slot) == status else 1
            self.previous[slot] = status
            if self.count[slot] < config.SENSOR_STABLE_READINGS:
                result[slot] = {"distance_cm": None, "status": "Unknown"}
            else:
                result[slot] = {"distance_cm": round(distance, 2), "status": status}
        return result


def sensors_worker(hardware):
    filter_state = SensorFilter()
    connected = None
    while not STOP_EVENT.is_set():
        start = time.monotonic()
        try:
            if hardware is None:
                readings = json.loads(config.SIMULATION_SENSOR_FILE.read_text())
                if not isinstance(readings, dict):
                    readings = {}
            else:
                readings = hardware.read_all(STOP_EVENT)
        except (OSError, ValueError, RuntimeError):
            logging.warning("Sensor readings unavailable")
            readings = {}
        with CAMERA_LOCK:
            last = CAMERA_STATE["last_frame"]
        result = api_request("/api/sensors/update", {
            "source": config.SENSOR_SOURCE, "slots": filter_state.update(readings),
            "camera_online": last is not None and time.monotonic() - last < config.HARDWARE_OFFLINE_TIMEOUT
        })
        ok = result.get("success") is True
        if ok != connected:
            logging.info("Sensor synchronization: %s", "online" if ok else "offline")
            connected = ok
        STOP_EVENT.wait(max(0, config.SENSOR_INTERVAL - (time.monotonic() - start)))


def gate_cycle(hardware, pass_type, booking_id, cycle_id):
    if hardware is None:
        logging.info("Simulated %s authorization for booking %s", pass_type, booking_id)
        return
    # This controls a miniature barrier only; there is no vehicle passage sensor.
    completed = False
    try:
        if STOP_EVENT.is_set():
            return
        hardware.move(pass_type, config.SERVO_OPEN_DUTY)
        logging.info("%s miniature gate open command, booking %s", pass_type, booking_id)
        if not STOP_EVENT.wait(config.SERVO_OPEN_SECONDS):
            hardware.move(pass_type, config.SERVO_CLOSED_DUTY)
            completed = True
    except Exception:
        logging.exception("Prototype gate command failed")
    finally:
        for attempt in range(3):
            result = api_request("/api/rpi/gate-result", {
                "cycle_id": cycle_id, "completed": completed
            })
            if result.get("success"):
                break
            if STOP_EVENT.wait(0.5):
                break
        else:
            logging.error("Gate result not synchronized; administrator review required")


def camera_worker(hardware):
    try:
        import cv2
        from pyzbar.pyzbar import decode
    except (ImportError, OSError):
        logging.error("IP Webcam decoder dependencies missing")
        return
    last_scans = {}
    while not STOP_EVENT.is_set():
        cap = None
        try:
            # FFmpeg-backed HTTP stream, with bounded connection/read waits.
            cap = cv2.VideoCapture(config.CAMERA_SOURCE, cv2.CAP_FFMPEG,
                                   [cv2.CAP_PROP_OPEN_TIMEOUT_MSEC, 5000,
                                    cv2.CAP_PROP_READ_TIMEOUT_MSEC, 5000])
            if not cap.isOpened():
                logging.warning("IP Webcam unavailable; retrying")
            else:
                logging.info("Dedicated IP Webcam connected")
                while not STOP_EVENT.is_set():
                    ok, frame = cap.read()
                    if not ok:
                        break
                    now = time.monotonic()
                    with CAMERA_LOCK:
                        CAMERA_STATE["last_frame"] = now
                    last_scans = {key: t for key, t in last_scans.items() if now - t < config.QR_SCAN_COOLDOWN}
                    for barcode in decode(frame):
                        if barcode.type != "QRCODE":
                            continue
                        try:
                            code = barcode.data.decode("utf-8").strip()
                        except UnicodeDecodeError:
                            continue
                        match = QR_PATTERN.fullmatch(code)
                        if not match or code in last_scans:
                            continue
                        last_scans[code] = now
                        result = api_request("/api/rpi/camera-scan", {"qr_data": code})
                        if (result.get("success") is True and result.get("verified") is True
                            and result.get("test_mode") is config.SIMULATION_MODE
                            and result.get("pass_type") == match.group(1)
                            and result.get("booking_id") == int(match.group(2))
                            and (hardware is None or isinstance(result.get("cycle_id"), str))):
                            gate_cycle(hardware, match.group(1), int(match.group(2)), result.get("cycle_id"))
                        else:
                            logging.warning("QR rejected or authorization unavailable")
                        break  # Never move both gates from a single frame.
                    STOP_EVENT.wait(0.05)
        except Exception as exc:
            logging.warning("IP Webcam processing error: %s", type(exc).__name__)
        finally:
            with CAMERA_LOCK:
                CAMERA_STATE["last_frame"] = None
            if cap is not None:
                cap.release()
        STOP_EVENT.wait(config.CAMERA_RETRY_INTERVAL)


def valid_camera():
    url = urlsplit(config.CAMERA_SOURCE)
    return config.CAMERA_TYPE == "IP_WEBCAM" and url.scheme in ("http", "https") and bool(url.hostname)


def main():
    config.LOG_FOLDER.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    url = urlsplit(config.SERVER_URL)
    if not config.HARDWARE_API_KEY or url.scheme != "http" or url.hostname != "127.0.0.1" or url.username or url.password or url.path not in ("", "/") or url.query or url.fragment:
        logging.error("Controller requires private key and local server URL")
        return 1
    hardware = None
    if not config.SIMULATION_MODE:
        model_path = Path("/proc/device-tree/model")
        if not model_path.is_file() or b"Raspberry Pi" not in model_path.read_bytes():
            logging.error("GPIO mode is available only on Raspberry Pi")
            return 1
        try:
            import RPi.GPIO as GPIO
            from gpio_controller import PrototypeGPIO
            hardware = PrototypeGPIO(GPIO)
        except Exception:
            logging.exception("GPIO initialization failed; no simulated fallback")
            return 1
    signal.signal(signal.SIGTERM, lambda *_: STOP_EVENT.set())
    signal.signal(signal.SIGINT, lambda *_: STOP_EVENT.set())
    logging.info("Mode: %s; threshold: %.1f cm", config.SENSOR_SOURCE, config.SENSOR_THRESHOLD_CM)
    workers = [threading.Thread(target=sensors_worker, args=(hardware,), name="SensorMonitor", daemon=True)]
    if valid_camera():
        workers.append(threading.Thread(target=camera_worker, args=(hardware,), name="QRScanner", daemon=True))
    else:
        logging.info("Scanner disabled; configure dedicated IP Webcam in .env")
    for worker in workers:
        worker.start()
    code = 0
    try:
        while not STOP_EVENT.wait(1):
            if not workers[0].is_alive():
                logging.error("Sensor worker stopped")
                code = 1
                break
    finally:
        STOP_EVENT.set()
        # GPIO must not be cleaned up while a worker is still manipulating it.
        for worker in workers:
            worker.join(timeout=12)
        if hardware is not None and not any(w.is_alive() for w in workers):
            hardware.close()
    return code


if __name__ == "__main__":
    sys.exit(main())
