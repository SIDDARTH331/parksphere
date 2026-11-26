# ============================================================
# Smart Parking Management System - Database Initializer & Seeder
# ============================================================

import os
import sqlite3
from database import DB_PATH, get_connection
import models

def init_db():
    conn = get_connection()
    schema_path = os.path.join(os.path.dirname(__file__), "schema.sql")
    with open(schema_path, "r") as f:
        schema_sql = f.read()
    conn.executescript(schema_sql)
    conn.commit()
    conn = get_connection()
    # Ensure new columns exist on existing databases
    try:
        conn.execute("ALTER TABLE parking_slots ADD COLUMN distance_cm REAL DEFAULT 99.0;")
        conn.commit()
    except Exception:
        pass
    try:
        conn.execute("ALTER TABLE parking_slots ADD COLUMN last_sensor_update DATETIME;")
        conn.commit()
    except Exception:
        pass
    conn.close()

    # Check if slots already seeded
    existing_slots = models.get_all_slots()
    if not existing_slots:
        print("[DB] Seeding parking slots...")
        # Create Section A (Standard: A1 to A10)
        for i in range(1, 11):
            slot_num = f"A{i}"
            status = "Available"
            if slot_num in ["A2", "A6"]:
                status = "Occupied"
            elif slot_num in ["A4", "A9"]:
                status = "Reserved"
            conn = get_connection()
            conn.execute("INSERT INTO parking_slots (slot_number, slot_type, status) VALUES (?, ?, ?)",
                         (slot_num, "Standard 4-Wheeler", status))
            conn.commit()
            conn.close()

        # Create Section B (EV / Compact: B1 to B10)
        for i in range(1, 11):
            slot_num = f"B{i}"
            status = "Available"
            if slot_num in ["B1", "B4"]:
                status = "Occupied"
            elif slot_num in ["B5", "B8"]:
                status = "Reserved"
            conn = get_connection()
            conn.execute("INSERT INTO parking_slots (slot_number, slot_type, status) VALUES (?, ?, ?)",
                         (slot_num, "EV / Compact", status))
            conn.commit()
            conn.close()
        print("[DB] 20 Parking slots seeded.")

    # Check if admin user exists
    admin = models.login_user("admin@gmail.com", "admin123")
    if not admin:
        print("[DB] Creating default administrator...")
        models.create_user(
            username="Admin",
            email="admin@gmail.com",
            phone="+91 9876543210",
            password="admin123",
            role="Super Administrator"
        )

    # Seed default system settings
    models.set_setting("total_slots", "100")
    models.set_setting("hourly_rate", "30")
    models.set_setting("opening_time", "08:00")
    models.set_setting("closing_time", "22:00")
    models.set_setting("email_notifications", "true")
    models.set_setting("sms_notifications", "false")
    models.set_setting("low_parking_alert", "true")
    models.set_setting("payment_notifications", "true")
    models.set_setting("theme", "Light Theme")
    models.set_setting("language", "English")
    models.set_setting("two_factor_auth", "false")
    models.set_setting("auto_logout", "true")
    models.set_setting("qr_validation", "true")

    # Seed initial demo bookings if none exist
    recent = models.get_recent_bookings(1)
    if not recent:
        print("[DB] Seeding demo bookings and payments...")
        b1 = models.create_booking(1, 2, "KA01AB1234", amount=120.0)
        models.make_payment(b1, 120.0, "Google Pay", "Success")
        models.vehicle_entry(b1)

        b2 = models.create_booking(1, 11, "KA05CD7890", amount=90.0)
        models.make_payment(b2, 90.0, "PhonePe", "Success")
        models.vehicle_entry(b2)

        b3 = models.create_booking(1, 4, "KA03EF4567", amount=60.0)
        models.make_payment(b3, 60.0, "Paytm", "Success")

        b4 = models.create_booking(1, 14, "KA04GH3210", amount=150.0)
        models.make_payment(b4, 150.0, "BHIM UPI", "Success")
        models.vehicle_entry(b4)

    print("[DB] Database initialization complete.")

if __name__ == "__main__":
    init_db()
