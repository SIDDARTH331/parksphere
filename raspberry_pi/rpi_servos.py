#!/usr/bin/env python3
# ==============================================================================
# Smart Parking Management System - Raspberry Pi Dual Servo Controller Test
# Hardware:
#   - Entry Servo (SG90): GPIO 18 (Physical Pin 12)
#   - Exit Servo  (SG90): GPIO 13 (Physical Pin 33)
# ==============================================================================

import time
import sys

ENTRY_SERVO_PIN = 18  # BCM GPIO 18 (Pin 12)
EXIT_SERVO_PIN  = 13  # BCM GPIO 13 (Pin 33)

HAS_GPIO = False
pwm_entry = None
pwm_exit = None

try:
    import RPi.GPIO as GPIO
    GPIO.setmode(GPIO.BCM)
    GPIO.setwarnings(False)
    GPIO.setup(ENTRY_SERVO_PIN, GPIO.OUT)
    GPIO.setup(EXIT_SERVO_PIN, GPIO.OUT)
    
    # 50 Hz PWM
    pwm_entry = GPIO.PWM(ENTRY_SERVO_PIN, 50)
    pwm_exit = GPIO.PWM(EXIT_SERVO_PIN, 50)
    pwm_entry.start(0)
    pwm_exit.start(0)
    HAS_GPIO = True
    print("[RPI] Dual Servo PWM initialized on GPIO 18 (Entry) and GPIO 13 (Exit).")
except (ImportError, RuntimeError):
    print("[SIMULATOR] RPi.GPIO not found. Running in Software Simulation Mode.")

def set_angle(pwm_instance, angle, pin_name="Servo"):
    """Sets angle for SG90 servo (0° to 90°)."""
    if HAS_GPIO and pwm_instance:
        duty = 2.5 + (angle / 18.0)
        pwm_instance.ChangeDutyCycle(duty)
        time.sleep(0.4)
        pwm_instance.ChangeDutyCycle(0)
    else:
        print(f"[SIMULATOR] {pin_name} moved to {angle} degrees.")

def test_entry_gate():
    print("\n>>> Testing ENTRY GATE Servo (GPIO 18)...")
    print("Opening Entry Barrier (90°)...")
    set_angle(pwm_entry, 90, "Entry Servo (GPIO 18)")
    time.sleep(3)
    print("Closing Entry Barrier (0°)...")
    set_angle(pwm_entry, 0, "Entry Servo (GPIO 18)")
    print("✓ Entry Gate test complete.")

def test_exit_gate():
    print("\n>>> Testing EXIT GATE Servo (GPIO 13)...")
    print("Opening Exit Barrier (90°)...")
    set_angle(pwm_exit, 90, "Exit Servo (GPIO 13)")
    time.sleep(3)
    print("Closing Exit Barrier (0°)...")
    set_angle(pwm_exit, 0, "Exit Servo (GPIO 13)")
    print("✓ Exit Gate test complete.")

def main():
    print("==========================================================")
    print("  🍓 Raspberry Pi Dual Servo Barrier Arm Hardware Test")
    print("==========================================================")
    
    # Reset both to 0 (closed)
    set_angle(pwm_entry, 0, "Entry")
    set_angle(pwm_exit, 0, "Exit")
    time.sleep(1)

    test_entry_gate()
    time.sleep(1)
    test_exit_gate()

    if HAS_GPIO:
        pwm_entry.stop()
        pwm_exit.stop()
        GPIO.cleanup()
    print("\nAll servo tests passed successfully!")

if __name__ == "__main__":
    main()
