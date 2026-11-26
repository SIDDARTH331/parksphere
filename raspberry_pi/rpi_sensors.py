#!/usr/bin/env python3
# ==============================================================================
# Smart Parking Management System - 4 Ultrasonic Sensors (HC-SR04)
# Hardware: Raspberry Pi 3B / 4 + 4x HC-SR04 Ultrasonic Sensors
# Monitors Parking Bays: Slot A1, Slot A2, Slot A3, Slot A4
# ==============================================================================
# Pin Mapping (BCM GPIO):
#   - Sensor 1 (Slot A1): TRIG = GPIO 23 (Pin 16), ECHO = GPIO 24 (Pin 18)
#   - Sensor 2 (Slot A2): TRIG = GPIO 25 (Pin 22), ECHO = GPIO 8  (Pin 24)
#   - Sensor 3 (Slot A3): TRIG = GPIO 7  (Pin 26), ECHO = GPIO 1  (Pin 28)
#   - Sensor 4 (Slot A4): TRIG = GPIO 12 (Pin 32), ECHO = GPIO 16 (Pin 36)
# ==============================================================================

import time
import sys
import os
import json
import urllib.request

SERVER_URL = os.environ.get("SERVER_URL", "http://127.0.0.1:5001/api/sensors/update")
DISTANCE_THRESHOLD_CM = 15.0  # Under 15 cm = Car is parked (Occupied)

SENSORS = [
    {"slot": "A1", "trig": 23, "echo": 24},
    {"slot": "A2", "trig": 25, "echo": 8},
    {"slot": "A3", "trig": 7,  "echo": 1},
    {"slot": "A4", "trig": 12, "echo": 16}
]

HAS_GPIO = False
try:
    import RPi.GPIO as GPIO
    GPIO.setmode(GPIO.BCM)
    GPIO.setwarnings(False)
    for s in SENSORS:
        GPIO.setup(s["trig"], GPIO.OUT)
        GPIO.setup(s["echo"], GPIO.IN)
        GPIO.output(s["trig"], False)
    time.sleep(0.5)
    HAS_GPIO = True
    print("[RPI] 4 Ultrasonic Sensors GPIO configured successfully.")
except (ImportError, RuntimeError):
    print("[SIMULATOR] RPi.GPIO not found. Running in 4-Sensor Simulation Mode.")

def measure_distance(trig_pin, echo_pin):
    if not HAS_GPIO:
        import random
        return random.choice([7.8, 9.1, 42.5, 68.0])

    GPIO.output(trig_pin, True)
    time.sleep(0.00001)
    GPIO.output(trig_pin, False)

    pulse_start = time.time()
    pulse_end = time.time()
    timeout = time.time() + 0.04

    while GPIO.input(echo_pin) == 0:
        pulse_start = time.time()
        if pulse_start > timeout:
            return 99.0

    while GPIO.input(echo_pin) == 1:
        pulse_end = time.time()
        if pulse_end > timeout:
            return 99.0

    pulse_duration = pulse_end - pulse_start
    distance = (pulse_duration * 34300) / 2
    return round(distance, 1)

def read_all_sensors():
    results = {}
    for s in SENSORS:
        dist = measure_distance(s["trig"], s["echo"])
        status = "Occupied" if dist < DISTANCE_THRESHOLD_CM else "Available"
        results[s["slot"]] = {
            "status": status,
            "distance_cm": dist
        }
        time.sleep(0.04)
    return results

def send_telemetry(data_dict):
    try:
        payload = json.dumps({"slots": data_dict}).encode("utf-8")
        req = urllib.request.Request(
            SERVER_URL,
            data=payload,
            headers={"Content-Type": "application/json", "User-Agent": "RPI-Sensors/1.0"}
        )
        with urllib.request.urlopen(req, timeout=3) as resp:
            return resp.status == 200
    except Exception:
        return False

def main():
    print("==========================================================")
    print("  🍓 Raspberry Pi 4-Ultrasonic Sensor Telemetry Daemon")
    print(f"  Target Server API: {SERVER_URL}")
    print("==========================================================")

    last_status = {}

    while True:
        sensor_data = read_all_sensors()
        current_status = {slot: data["status"] for slot, data in sensor_data.items()}

        display = " | ".join([f"{slot}: {sensor_data[slot]['distance_cm']}cm ({sensor_data[slot]['status']})" for slot in sensor_data])
        print(f"[Telemetry] {display}")

        # Sync with database
        send_telemetry(sensor_data)

        time.sleep(2)

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        if HAS_GPIO:
            GPIO.cleanup()
        sys.exit(0)
