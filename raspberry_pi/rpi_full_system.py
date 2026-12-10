
#!/usr/bin/env python3
# ==============================================================================
# ParkSphere - MASTER RASPBERRY PI INTEGRATED CONTROLLER
# ==============================================================================

import time
import sys
import os
import threading
import json
import urllib.request

SERVER_URL = os.environ.get("SERVER_URL", "http://127.0.0.1:5001")
CAMERA_SOURCE = os.environ.get("CAMERA_SOURCE", "0")
HARDWARE_API_KEY = os.environ.get("HARDWARE_API_KEY", "")

# ==============================================================================
# GPIO PIN CONFIGURATION
# ==============================================================================

ENTRY_SERVO_PIN = 18
EXIT_SERVO_PIN = 13

SENSORS = [
    {"slot": "A1", "trig": 23, "echo": 24},
    {"slot": "A2", "trig": 25, "echo": 8},
    {"slot": "A3", "trig": 7, "echo": 1},
    {"slot": "A4", "trig": 12, "echo": 16}
]

HAS_GPIO = False
pwm_entry = None
pwm_exit = None

try:
    import RPi.GPIO as GPIO

    GPIO.setmode(GPIO.BCM)
    GPIO.setwarnings(False)

    # Setup Servos
    GPIO.setup(ENTRY_SERVO_PIN, GPIO.OUT)
    GPIO.setup(EXIT_SERVO_PIN, GPIO.OUT)

    pwm_entry = GPIO.PWM(ENTRY_SERVO_PIN, 50)
    pwm_exit = GPIO.PWM(EXIT_SERVO_PIN, 50)

    pwm_entry.start(0)
    pwm_exit.start(0)

    # Setup Ultrasonic Sensors
    for s in SENSORS:
        GPIO.setup(s["trig"], GPIO.OUT)
        GPIO.setup(s["echo"], GPIO.IN)
        GPIO.output(s["trig"], False)

    HAS_GPIO = True

    print("[RPI] All GPIO pins initialized (Servos + 4 Ultrasonic Sensors).")

except (ImportError, RuntimeError):
    print("[SIMULATOR] RPi.GPIO not available. Operating in simulation mode.")


# ==============================================================================
# HARDWARE SERVO FUNCTIONS
# ==============================================================================

def set_servo_angle(pwm_inst, angle, name):

    if HAS_GPIO and pwm_inst:
        duty = 2.5 + (angle / 18.0)
        pwm_inst.ChangeDutyCycle(duty)
        time.sleep(0.4)
        pwm_inst.ChangeDutyCycle(0)

    else:
        print(f"[SIMULATOR] {name} moved to {angle}°")


def open_entry_barrier():

    print("\n>>> 🟢 [ENTRY GATE] RAISING ENTRY BARRIER (GPIO 18 -> 90°)...")

    set_servo_angle(pwm_entry, 90, "Entry Servo")

    time.sleep(5)

    print(">>> 🔴 [ENTRY GATE] CLOSING ENTRY BARRIER (GPIO 18 -> 0°)...")

    set_servo_angle(pwm_entry, 0, "Entry Servo")


def open_exit_barrier():

    print("\n>>> 🟢 [EXIT GATE] RAISING EXIT BARRIER (GPIO 13 -> 90°)...")

    set_servo_angle(pwm_exit, 90, "Exit Servo")

    time.sleep(5)

    print(">>> 🔴 [EXIT GATE] CLOSING EXIT BARRIER (GPIO 13 -> 0°)...")

    set_servo_angle(pwm_exit, 0, "Exit Servo")


# ==============================================================================
# THREAD 1: ULTRASONIC SENSORS TELEMETRY
# ==============================================================================

def measure_distance(trig, echo):

    if not HAS_GPIO:
        import random
        return random.choice([8.2, 9.5, 45.0, 72.0])

    GPIO.output(trig, True)
    time.sleep(0.00001)
    GPIO.output(trig, False)

    pulse_start = time.time()
    pulse_end = time.time()
    timeout = time.time() + 0.04

    while GPIO.input(echo) == 0:
        pulse_start = time.time()

        if pulse_start > timeout:
            return 99.0

    while GPIO.input(echo) == 1:
        pulse_end = time.time()

        if pulse_end > timeout:
            return 99.0

    duration = pulse_end - pulse_start

    return round((duration * 34300) / 2, 1)


def ultrasonic_sensors_worker():

    print("[THREAD 1] 4× Ultrasonic Sensor Monitor started.")

    endpoint = f"{SERVER_URL}/api/sensors/update"

    while True:

        sensor_data = {}

        for s in SENSORS:

            dist = measure_distance(s["trig"], s["echo"])

            status = "Occupied" if dist <= 5.0 else "Available"

            sensor_data[s["slot"]] = {
                "status": status,
                "distance_cm": dist
            }

            time.sleep(0.04)

        # Sync with Flask Backend and Database
        try:

            payload = json.dumps({
                "slots": sensor_data
            }).encode("utf-8")

            req = urllib.request.Request(
                endpoint,
                data=payload,
                headers={
                    "Content-Type": "application/json",
                    "User-Agent": "RPI-Worker/1.0",
                    "X-Hardware-Key": HARDWARE_API_KEY
                }
            )

            with urllib.request.urlopen(req, timeout=3) as resp:
                resp.read()

        except Exception as e:
            print(f"[Sensor Sync Error] {e}")

        time.sleep(2)


# ==============================================================================
# THREAD 2: EXIT GATE SERVER POLLING
# ==============================================================================

def exit_gate_poll_worker():

    print("[THREAD 2] Exit Gate Poller started.")

    endpoint = f"{SERVER_URL}/api/rpi/exit-gate-poll"

    while True:

        try:

            req = urllib.request.Request(
                endpoint,
                headers={
                    "User-Agent": "RPI-ExitGate/1.0",
                    "X-Hardware-Key": HARDWARE_API_KEY
                }
            )

            with urllib.request.urlopen(req, timeout=3) as resp:

                if resp.status == 200:

                    data = json.loads(
                        resp.read().decode("utf-8")
                    )

                    if data.get("open") is True:
                        open_exit_barrier()

        except Exception as e:
            print(f"[Exit Gate Error] {e}")

        time.sleep(1)


# ==============================================================================
# THREAD 3: USB PHONE CAMERA QR SCANNER
# ==============================================================================

def camera_qr_worker():

    print("[THREAD 3] USB Mobile Phone Camera QR Scanner initializing...")

    try:

        import cv2
        from pyzbar.pyzbar import decode

    except ImportError:

        print("[THREAD 3] OpenCV / Pyzbar not installed.")
        print("[THREAD 3] Camera scanning thread disabled.")

        return

    source = (
        int(CAMERA_SOURCE)
        if CAMERA_SOURCE.isdigit()
        else CAMERA_SOURCE
    )

    cap = cv2.VideoCapture(source)

    if not cap.isOpened():

        print(f"[THREAD 3] Camera source '{CAMERA_SOURCE}' not detected.")
        print("[THREAD 3] Use IP Webcam or phone web scanner.")

        cap.release()
        return

    print("✓ USB Mobile Camera connected! Ready to scan QR codes.")

    last_scan = 0

    try:

        while True:

            ret, frame = cap.read()

            if not ret:
                time.sleep(0.1)
                continue

            barcodes = decode(frame)

            for barcode in barcodes:

                qr_text = barcode.data.decode("utf-8")

                if (time.time() - last_scan) > 7:

                    last_scan = time.time()

                    print("[QR SCAN] QR code detected.")

                    # Send QR data to backend
                    try:

                        endpoint = f"{SERVER_URL}/api/rpi/camera-scan"

                        payload = json.dumps({
                            "qr_data": qr_text,
                            "method": "USB_PHONE_CAM"
                        }).encode("utf-8")

                        req = urllib.request.Request(
                            endpoint,
                            data=payload,
                            headers={
                                "Content-Type": "application/json",
                                "X-Hardware-Key": HARDWARE_API_KEY
                            }
                        )

                        with urllib.request.urlopen(req, timeout=3) as resp:

                            data = json.loads(
                                resp.read().decode("utf-8")
                            )

                            if data.get("verified"):

                                print(f"✓ {data.get('message')}")

                                open_entry_barrier()

                    except Exception as e:

                        print(f"[Scan Error] {e}")

            time.sleep(0.04)

    finally:

        cap.release()


# ==============================================================================
# MAIN ENTRYPOINT
# ==============================================================================

def main():

    print("============================================================")
    print("       PARKSPHERE - RASPBERRY PI HARDWARE CONTROLLER")
    print("============================================================")
    print(f"Backend Server : {SERVER_URL}")
    print("Sensors        : 4× Ultrasonic (A1, A2, A3, A4)")
    print("Entry Servo    : GPIO 18")
    print("Exit Servo     : GPIO 13")
    print("============================================================")

    if not HARDWARE_API_KEY:

        print("[ERROR] Hardware API key is not configured.")
        print("[ERROR] Complete ParkSphere setup before starting.")

        if HAS_GPIO:
            pwm_entry.stop()
            pwm_exit.stop()
            GPIO.cleanup()

        sys.exit(1)

    # Start Worker Threads
    t1 = threading.Thread(
        target=ultrasonic_sensors_worker,
        daemon=True
    )

    t2 = threading.Thread(
        target=exit_gate_poll_worker,
        daemon=True
    )

    t3 = threading.Thread(
        target=camera_qr_worker,
        daemon=True
    )

    t1.start()
    t2.start()
    t3.start()

    try:

        while True:
            time.sleep(1)

    except KeyboardInterrupt:

        print("\nTerminating ParkSphere Hardware Controller.")

        if HAS_GPIO:

            pwm_entry.stop()
            pwm_exit.stop()
            GPIO.cleanup()

        sys.exit(0)


if __name__ == "__main__":
    main()
