#!/usr/bin/env python3
# ==============================================================================
# Smart Parking Management System - USB Mobile Phone Camera QR Scanner
# Hardware: Raspberry Pi 3B / 4 + Mobile Phone as Webcam (via USB Cable)
# Features: Real-time QR Code scanning via OpenCV & Pyzbar + Auto Entry Gate Trigger
# ==============================================================================

import time
import sys
import os
import json
import urllib.request

SERVER_URL = os.environ.get("SERVER_URL", "http://127.0.0.1:5001")
CAMERA_SOURCE = os.environ.get("CAMERA_SOURCE", "http://10.99.110.249:8080/video")  # '0' for /dev/video0 or URL e.g. 'http://192.168.42.129:8080/video'

# Check if OpenCV and Pyzbar are installed
try:
    import cv2
    from pyzbar.pyzbar import decode
    HAS_OPENCV = True
except ImportError:
    HAS_OPENCV = False
    print("[WARNING] OpenCV or Pyzbar not installed. Run: pip3 install opencv-python pyzbar")

# Check for Raspberry Pi GPIO to directly trigger entry servo
HAS_GPIO = False
pwm_entry = None
try:
    import RPi.GPIO as GPIO
    GPIO.setmode(GPIO.BCM)
    GPIO.setwarnings(False)
    GPIO.setup(18, GPIO.OUT)
    pwm_entry = GPIO.PWM(18, 50)
    pwm_entry.start(0)
    HAS_GPIO = True
except (ImportError, RuntimeError):
    pass

def trigger_entry_servo():
    """Swings Entry Servo on GPIO 18 to 90 degrees for 5 seconds."""
    print(">>> [HARDWARE] Raising ENTRY BARRIER ARM (GPIO 18 -> 90°)...")
    if HAS_GPIO and pwm_entry:
        duty = 2.5 + (90.0 / 18.0)
        pwm_entry.ChangeDutyCycle(duty)
        time.sleep(0.4)
        pwm_entry.ChangeDutyCycle(0)

        time.sleep(5)  # Vehicle passing through

        duty_close = 2.5 + (0.0 / 18.0)
        pwm_entry.ChangeDutyCycle(duty_close)
        time.sleep(0.4)
        pwm_entry.ChangeDutyCycle(0)
    else:
        print("[SIMULATOR] Entry Servo moved to 90° (5s) then 0°.")

def verify_qr_with_backend(qr_text):
    """Sends scanned QR text to Flask backend to verify and update MySQL/SQLite database."""
    endpoint = f"{SERVER_URL}/api/rpi/camera-scan"
    try:
        payload = json.dumps({
            "qr_data": qr_text,
            "method": "RPI_USB_PHONE_CAM"
        }).encode("utf-8")

        req = urllib.request.Request(
            endpoint,
            data=payload,
            headers={"Content-Type": "application/json", "User-Agent": "RPI-CameraScanner/1.0"}
        )
        with urllib.request.urlopen(req, timeout=4) as response:
            if response.status == 200:
                data = json.loads(response.read().decode("utf-8"))
                return data
    except Exception as e:
        print(f"[Backend Error] {e}")
    return None

def start_camera_scanner():
    if not HAS_OPENCV:
        print("[ERROR] Cannot start camera without opencv-python and pyzbar.")
        return

    print("==========================================================")
    print("  📱 Raspberry Pi USB Mobile Phone Camera QR Scanner")
    print(f"  Camera Source: {CAMERA_SOURCE}")
    print(f"  Backend URL:   {SERVER_URL}")
    print("==========================================================")

    # If numeric, convert to int for /dev/videoX
    source = int(CAMERA_SOURCE) if CAMERA_SOURCE.isdigit() else CAMERA_SOURCE
    cap = cv2.VideoCapture(source)

    if not cap.isOpened():
        print(f"[ERROR] Could not open camera at {CAMERA_SOURCE}.")
        print("Tip: If using USB tethering + IP Webcam app, set:")
        print("export CAMERA_SOURCE='http://192.168.42.129:8080/video'")
        return

    print("✓ Camera stream connected! Point camera at QR Code pass...")
    last_scanned_time = 0
    COOLDOWN_SECONDS = 8  # Prevent double scanning same car

    while True:
        ret, frame = cap.read()
        if not ret:
            time.sleep(0.1)
            continue

        # Decode QR codes in current frame
        barcodes = decode(frame)
        for barcode in barcodes:
            qr_data = barcode.data.decode("utf-8")
            now = time.time()

            if (now - last_scanned_time) > COOLDOWN_SECONDS:
                print(f"\n[QR DETECTED] Code: {qr_data}")
                last_scanned_time = now

                # Verify with Flask backend & database
                res = verify_qr_with_backend(qr_data)
                if res and res.get("verified"):
                    print(f"✓ {res.get('message', 'Booking Verified!')}")
                    # Operate Entry Gate Barrier Servo (GPIO 18)
                    trigger_entry_servo()
                else:
                    print("[X] Invalid or expired QR pass.")

        # Show visual preview if GUI environment is available
        try:
            cv2.imshow("Raspberry Pi Gate Scanner", frame)
            if cv2.waitKey(1) & 0xFF == ord('q'):
                break
        except Exception:
            # Running in headless terminal mode on Pi (no monitor)
            time.sleep(0.03)

    cap.release()
    cv2.destroyAllWindows()

if __name__ == "__main__":
    start_camera_scanner()
