# ============================================================
# Smart Parking Management System - Data Models & Business Logic
# Author : Siddarth (Integrated for Flask & SQLite/MySQL)
# ============================================================

import os
import secrets
from datetime import datetime, timedelta
from database import execute_query, get_connection

# ============================================================
# USER MODULE
# ============================================================

def create_user(username, email, phone, password, role="User"):
    query = """
    INSERT INTO users (username, email, phone, password, role)
    VALUES (?, ?, ?, ?, ?)
    """
    try:
        user_id = execute_query(query, (username, email, phone, password, role), commit=True)
        return {"id": user_id, "username": username, "email": email, "role": role}
    except Exception as e:
        print(f"[Models] Error creating user: {e}")
        return None


def login_user(email, password):
    query = "SELECT * FROM users WHERE email = ? AND password = ?"
    user = execute_query(query, (email, password), fetch_one=True)
    return user


def get_user(user_id):
    query = "SELECT id, username, email, phone, role, created_at FROM users WHERE id = ?"
    return execute_query(query, (user_id,), fetch_one=True)


def update_user(user_id, username, email, phone, role=None):
    if role:
        query = "UPDATE users SET username = ?, email = ?, phone = ?, role = ? WHERE id = ?"
        params = (username, email, phone, role, user_id)
    else:
        query = "UPDATE users SET username = ?, email = ?, phone = ? WHERE id = ?"
        params = (username, email, phone, user_id)
    execute_query(query, params, commit=True)
    return get_user(user_id)


def change_password(user_id, old_password, new_password):
    user = execute_query("SELECT id FROM users WHERE id = ? AND password = ?", (user_id, old_password), fetch_one=True)
    if not user:
        return False
    execute_query("UPDATE users SET password = ? WHERE id = ?", (new_password, user_id), commit=True)
    return True


# ============================================================
# PARKING SLOT MODULE
# ============================================================

def get_available_slots():
    query = "SELECT * FROM parking_slots WHERE status = 'Available' ORDER BY slot_number ASC"
    return execute_query(query, fetch_all=True)


def get_all_slots():
    query = "SELECT * FROM parking_slots ORDER BY slot_number ASC"
    return execute_query(query, fetch_all=True)


def get_slot_by_id(slot_id):
    query = "SELECT * FROM parking_slots WHERE slot_id = ?"
    return execute_query(query, (slot_id,), fetch_one=True)


def get_slot_by_number(slot_number):
    query = "SELECT * FROM parking_slots WHERE slot_number = ?"
    return execute_query(query, (slot_number,), fetch_one=True)


def update_slot_status(slot_id, status):
    query = "UPDATE parking_slots SET status = ? WHERE slot_id = ?"
    execute_query(query, (status, slot_id), commit=True)
    return True


# ============================================================
# BOOKING MODULE
# ============================================================

def create_booking(
    user_id,
    slot_id,
    vehicle_number,
    entry_time=None,
    exit_time=None,
    amount=30.0,
    booking_type="NORMAL"
):

    booking_type = booking_type.upper()

    if booking_type not in ("NORMAL", "PREBOOKING"):
        raise ValueError("Invalid booking type")

    now = datetime.now()

    if not entry_time:
        entry_time = now.strftime("%Y-%m-%d %H:%M:%S")

    if not exit_time:
        start = datetime.strptime(
            entry_time, "%Y-%m-%d %H:%M:%S"
        )
        exit_time = (start + timedelta(hours=2)).strftime(
            "%Y-%m-%d %H:%M:%S"
        )

    conn = get_connection()

    try:
        conn.execute("BEGIN IMMEDIATE")

        slot = conn.execute(
            """
            SELECT status FROM parking_slots
            WHERE slot_id = ?
            """,
            (slot_id,)
        ).fetchone()

        if not slot or slot["status"] != "Available":
            raise ValueError("Parking slot is unavailable")

        cursor = conn.execute(
            """
            INSERT INTO bookings
            (
                user_id, slot_id, vehicle_number,
                booking_time, entry_time, exit_time,
                amount, booking_status
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, 'Confirmed')
            """,
            (
                user_id,
                slot_id,
                vehicle_number.upper(),
                now.strftime("%Y-%m-%d %H:%M:%S"),
                entry_time,
                exit_time,
                amount
            )
        )

        booking_id = cursor.lastrowid

        conn.execute(
            """
            INSERT INTO booking_lifecycle
            (booking_id, booking_type)
            VALUES (?, ?)
            """,
            (booking_id, booking_type)
        )

        conn.execute(
            """
            UPDATE parking_slots
            SET status = 'Reserved'
            WHERE slot_id = ?
            """,
            (slot_id,)
        )

        conn.execute(
            """
            INSERT INTO parking_history
            (booking_id, action, action_time)
            VALUES (?, ?, ?)
            """,
            (
                booking_id,
                f"{booking_type} booking created",
                now.strftime("%Y-%m-%d %H:%M:%S")
            )
        )

        conn.commit()

        return booking_id

    except Exception:
        conn.rollback()
        raise

    finally:
        conn.close()

def cancel_booking(booking_id):
    booking = get_booking(booking_id)
    if not booking:
        return False
    execute_query("UPDATE bookings SET booking_status = 'Cancelled' WHERE booking_id = ?", (booking_id,), commit=True)
    if booking.get("slot_id"):
        update_slot_status(booking["slot_id"], "Available")
    log_history(booking_id, f"Booking #{booking_id} cancelled")
    return True


def get_booking(booking_id):
    query = """
    SELECT b.*, u.username, u.email, u.phone, s.slot_number, s.slot_type
    FROM bookings b
    LEFT JOIN users u ON b.user_id = u.id
    LEFT JOIN parking_slots s ON b.slot_id = s.slot_id
    WHERE b.booking_id = ?
    """
    return execute_query(query, (booking_id,), fetch_one=True)


def get_recent_bookings(limit=10):
    query = """
    SELECT b.*, u.username, s.slot_number, p.payment_status
    FROM bookings b
    LEFT JOIN users u ON b.user_id = u.id
    LEFT JOIN parking_slots s ON b.slot_id = s.slot_id
    LEFT JOIN payments p ON b.booking_id = p.booking_id
    ORDER BY b.booking_id DESC
    LIMIT ?
    """
    return execute_query(query, (limit,), fetch_all=True)


def get_user_bookings(user_id):
    query = """
    SELECT b.*, s.slot_number, s.slot_type, p.payment_status, p.payment_method
    FROM bookings b
    LEFT JOIN parking_slots s ON b.slot_id = s.slot_id
    LEFT JOIN payments p ON b.booking_id = p.booking_id
    WHERE b.user_id = ?
    ORDER BY b.booking_id DESC
    """
    return execute_query(query, (user_id,), fetch_all=True)


# ============================================================
# PAYMENT MODULE
# ============================================================

def make_payment(booking_id, amount, payment_method="UPI", payment_status="Success"):
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    query = """
    INSERT INTO payments (booking_id, amount, payment_method, payment_status, payment_time)
    VALUES (?, ?, ?, ?, ?)
    """
    payment_id = execute_query(query, (booking_id, amount, payment_method, payment_status, now), commit=True)
    log_history(booking_id, f"Payment of ₹{amount} received via {payment_method}")
    return payment_id


def payment_history():
    query = """
    SELECT p.*, b.vehicle_number, s.slot_number, u.username
    FROM payments p
    JOIN bookings b ON p.booking_id = b.booking_id
    LEFT JOIN parking_slots s ON b.slot_id = s.slot_id
    LEFT JOIN users u ON b.user_id = u.id
    ORDER BY p.payment_id DESC
    """
    return execute_query(query, fetch_all=True)


def get_booking_payment(booking_id):
    query = "SELECT * FROM payments WHERE booking_id = ? ORDER BY payment_id DESC LIMIT 1"
    return execute_query(query, (booking_id,), fetch_one=True)


# ============================================================
# QR CODE MODULE
# ============================================================

def generate_qr(booking_id, qr_dir):
    """
    Generates a secure QR code image for a booking and saves to static/qr_codes.
    """
    booking = get_booking(booking_id)
    if not booking:
        return None

    token = secrets.token_hex(8)
    qr_data = (
        f"SMART-PARK:ID={booking_id}:"
        f"VEHICLE={booking.get('vehicle_number', '')}:"
        f"SLOT={booking.get('slot_number', '')}:"
        f"TOKEN={token}"
    )

    os.makedirs(qr_dir, exist_ok=True)
    filename = f"qr_booking_{booking_id}.png"
    filepath = os.path.join(qr_dir, filename)
    rel_path = f"qr_codes/{filename}"

    try:
        import qrcode
        qr = qrcode.QRCode(
            version=1,
            error_correction=qrcode.constants.ERROR_CORRECT_M,
            box_size=10,
            border=2,
        )
        qr.add_data(qr_data)
        qr.make(fit=True)
        img = qr.make_image(fill_color="#1e3a8a", back_color="white")
        img.save(filepath)
    except Exception as e:
        print(f"[Models] QR Generation fallback: {e}")
        rel_path = f"https://api.qrserver.com/v1/create-qr-code/?size=220x220&data={qr_data}"

    # Save to database
    query = """
    INSERT INTO qr_codes (booking_id, qr_path, qr_token, generated_at)
    VALUES (?, ?, ?, ?)
    """
    execute_query(query, (booking_id, rel_path, token, datetime.now().strftime("%Y-%m-%d %H:%M:%S")), commit=True)
    log_history(booking_id, "QR Pass generated")
    return {"qr_path": rel_path, "token": token}


def get_qr(booking_id):
    query = "SELECT * FROM qr_codes WHERE booking_id = ? ORDER BY qr_id DESC LIMIT 1"
    return execute_query(query, (booking_id,), fetch_one=True)


# ============================================================
# PARKING ENTRY / EXIT
# ============================================================

def vehicle_entry(booking_id):
    booking = get_booking(booking_id)
    if not booking:
        return False
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    execute_query("UPDATE bookings SET entry_time = ?, booking_status = 'Active' WHERE booking_id = ?", (now, booking_id), commit=True)
    if booking.get("slot_id"):
        update_slot_status(booking["slot_id"], "Occupied")
    log_history(booking_id, f"Vehicle {booking.get('vehicle_number')} checked-in at Entry Gate")
    return True


def update_slot_by_number(slot_number, status, distance_cm=None):
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    if distance_cm is not None:
        query = "UPDATE parking_slots SET status = ?, distance_cm = ?, last_sensor_update = ? WHERE slot_number = ?"
        execute_query(query, (status, float(distance_cm), now, slot_number), commit=True)
    else:
        query = "UPDATE parking_slots SET status = ?, last_sensor_update = ? WHERE slot_number = ?"
        execute_query(query, (status, now, slot_number), commit=True)
    return True


def record_sensor_reading(slot_number, distance_cm, status):

    if status not in ("Occupied", "Available"):
        return False

    try:
        distance_cm = float(distance_cm)
    except (TypeError, ValueError):
        return False

    if not 2 <= distance_cm <= 400:
        return False

    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    conn = get_connection()

    try:
        conn.execute("BEGIN IMMEDIATE")

        slot = conn.execute(
            """
            SELECT * FROM parking_slots
            WHERE slot_number = ?
            """,
            (slot_number,)
        ).fetchone()

        if not slot:
            return False

        conn.execute(
            """
            INSERT INTO sensor_telemetry
            (slot_number, distance_cm, status, recorded_at)
            VALUES (?, ?, ?, ?)
            """,
            (slot_number, distance_cm, status, now)
        )

        booking = conn.execute(
            """
            SELECT b.booking_id, b.booking_status,
                   l.actual_entry_at, l.parked_at,
                   l.vacated_at
            FROM bookings b
            JOIN booking_lifecycle l
                ON b.booking_id = l.booking_id
            WHERE b.slot_id = ?
            AND b.booking_status IN ('Confirmed', 'Active')
            ORDER BY b.booking_id DESC
            LIMIT 1
            """,
            (slot["slot_id"],)
        ).fetchone()

        new_status = status

        if booking:

            booking_id = booking["booking_id"]

            if booking["booking_status"] == "Confirmed":
                new_status = "Reserved"

            elif booking["actual_entry_at"]:

                if status == "Occupied":

                    conn.execute(
                        """
                        UPDATE booking_lifecycle
                        SET parked_at = COALESCE(parked_at, ?),
                            vacated_at = NULL
                        WHERE booking_id = ?
                        """,
                        (now, booking_id)
                    )

                    new_status = "Occupied"

                elif booking["parked_at"]:

                    conn.execute(
                        """
                        UPDATE booking_lifecycle
                        SET vacated_at = COALESCE(vacated_at, ?)
                        WHERE booking_id = ?
                        """,
                        (now, booking_id)
                    )

                    new_status = "Reserved"

                else:
                    new_status = "Reserved"

            else:
                new_status = "Reserved"

        elif slot["status"] == "Reserved":
            new_status = "Reserved"

        conn.execute(
            """
            UPDATE parking_slots
            SET status = ?,
                distance_cm = ?,
                last_sensor_update = ?
            WHERE slot_number = ?
            """,
            (new_status, distance_cm, now, slot_number)
        )

        conn.commit()
        return True

    except Exception:
        conn.rollback()
        raise

    finally:
        conn.close()




def record_gate_event(gate_type, booking_id=None, vehicle_number=None, action="OPEN", method="USB_CAMERA_QR"):
    """Logs physical barrier gate movements (Entry / Exit servos)."""
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    query = """
    INSERT INTO gate_events (gate_type, booking_id, vehicle_number, action, method, triggered_at)
    VALUES (?, ?, ?, ?, ?, ?)
    """
    execute_query(query, (gate_type, booking_id, vehicle_number, action, method, now), commit=True)


def get_gate_events(limit=20):
    query = """
    SELECT * FROM gate_events ORDER BY event_id DESC LIMIT ?
    """
    return execute_query(query, (limit,), fetch_all=True)


def vehicle_exit(booking_id):
    booking = get_booking(booking_id)
    if not booking:
        return False
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    execute_query("UPDATE bookings SET exit_time = ?, booking_status = 'Completed' WHERE booking_id = ?", (now, booking_id), commit=True)
    if booking.get("slot_id"):
        update_slot_status(booking["slot_id"], "Available")
    log_history(booking_id, f"Vehicle {booking.get('vehicle_number')} checked-out at Exit Gate")
    return True



def calculate_exit_fare(booking_id, hourly_rate=None):

    import math

    booking = get_booking(booking_id)

    if not booking:
        return None

    lifecycle = get_booking_lifecycle(booking_id)

    if not lifecycle:
        return None

    if not lifecycle["actual_entry_at"]:
        return None

    if hourly_rate is None:
        hourly_rate = float(
            get_setting("hourly_rate", 30.0)
        )

    if not math.isfinite(hourly_rate) or hourly_rate < 0:
        return None

    entry_dt = datetime.fromisoformat(
        lifecycle["actual_entry_at"]
    )

    if lifecycle["vacated_at"]:

        exit_dt = datetime.fromisoformat(
            lifecycle["vacated_at"]
        )

    else:
        exit_dt = datetime.now()

    if exit_dt < entry_dt:
        return None

    duration_seconds = max(
        (exit_dt - entry_dt).total_seconds(),
        60
    )

    duration_hours = max(
        1, math.ceil(duration_seconds / 3600)
    )

    fare = round(
        duration_hours * hourly_rate, 2
    )

    already_paid = get_total_paid(booking_id)

    balance_due = round(
        max(0.0, fare - already_paid), 2
    )

    return {
        "booking_id": booking_id,
        "vehicle_number": booking.get("vehicle_number"),
        "slot_number": booking.get("slot_number"),
        "entry_time": entry_dt.strftime(
            "%Y-%m-%d %H:%M:%S"
        ),
        "exit_time": exit_dt.strftime(
            "%Y-%m-%d %H:%M:%S"
        ),
        "duration_hours": duration_hours,
        "hourly_rate": hourly_rate,
        "total_fare": fare,
        "already_paid": already_paid,
        "balance_due": balance_due,
        "is_cleared": balance_due <= 0.0,
        "vehicle_vacated": bool(
            lifecycle["vacated_at"]
        )
    }



# ============================================================
# HISTORY
# ============================================================

def log_history(booking_id, action):
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    query = "INSERT INTO parking_history (booking_id, action, action_time) VALUES (?, ?, ?)"
    execute_query(query, (booking_id, action, now), commit=True)


def get_history(limit=50):
    query = """
    SELECT h.*, b.vehicle_number, s.slot_number
    FROM parking_history h
    LEFT JOIN bookings b ON h.booking_id = b.booking_id
    LEFT JOIN parking_slots s ON b.slot_id = s.slot_id
    ORDER BY h.history_id DESC
    LIMIT ?
    """
    return execute_query(query, (limit,), fetch_all=True)


# ============================================================
# REPORTS & STATS
# ============================================================

def get_dashboard_stats():
    total_slots = execute_query("SELECT COUNT(*) as c FROM parking_slots", fetch_one=True)["c"] or 0
    available_slots = execute_query("SELECT COUNT(*) as c FROM parking_slots WHERE status = 'Available'", fetch_one=True)["c"] or 0
    occupied_slots = execute_query("SELECT COUNT(*) as c FROM parking_slots WHERE status = 'Occupied'", fetch_one=True)["c"] or 0
    reserved_slots = execute_query("SELECT COUNT(*) as c FROM parking_slots WHERE status = 'Reserved'", fetch_one=True)["c"] or 0

    today = datetime.now().strftime("%Y-%m-%d")
    revenue_today = execute_query("SELECT SUM(amount) as s FROM payments WHERE payment_status = 'Success' AND payment_time LIKE ?", (f"{today}%",), fetch_one=True)["s"] or 0.0
    total_revenue = execute_query("SELECT SUM(amount) as s FROM payments WHERE payment_status = 'Success'", fetch_one=True)["s"] or 0.0

    bookings_today = execute_query("SELECT COUNT(*) as c FROM bookings WHERE booking_time LIKE ?", (f"{today}%",), fetch_one=True)["c"] or 0
    total_bookings = execute_query("SELECT COUNT(*) as c FROM bookings", fetch_one=True)["c"] or 0

    return {
        "total_slots": total_slots,
        "available_slots": available_slots,
        "occupied_slots": occupied_slots,
        "reserved_slots": reserved_slots,
        "revenue_today": float(revenue_today),
        "total_revenue": float(total_revenue),
        "bookings_today": bookings_today,
        "total_bookings": total_bookings,
        "occupancy_rate": round(((occupied_slots + reserved_slots) / max(total_slots, 1)) * 100, 1)
    }


def get_reports():
    stats = get_dashboard_stats()
    stats["registered_vehicles"] = execute_query("SELECT COUNT(DISTINCT vehicle_number) as c FROM bookings", fetch_one=True)["c"] or 0
    stats["most_used_slot"] = execute_query("""
        SELECT s.slot_number, COUNT(b.booking_id) as cnt
        FROM bookings b
        JOIN parking_slots s ON b.slot_id = s.slot_id
        GROUP BY s.slot_number
        ORDER BY cnt DESC LIMIT 1
    """, fetch_one=True)
    if stats["most_used_slot"]:
        stats["most_used_slot"] = stats["most_used_slot"]["slot_number"]
    else:
        stats["most_used_slot"] = "A4"

    stats["pending_payments"] = execute_query("SELECT COUNT(*) as c FROM bookings b LEFT JOIN payments p ON b.booking_id = p.booking_id WHERE p.payment_id IS NULL", fetch_one=True)["c"] or 0

    return stats


# ============================================================
# SYSTEM SETTINGS
# ============================================================

def get_setting(key, default=None):
    row = execute_query("SELECT setting_value FROM system_settings WHERE setting_key = ?", (key,), fetch_one=True)
    return row["setting_value"] if row else default


def set_setting(key, value):
    execute_query("""
        INSERT INTO system_settings (setting_key, setting_value) VALUES (?, ?)
        ON CONFLICT(setting_key) DO UPDATE SET setting_value = excluded.setting_value
    """, (key, str(value)), commit=True)


def get_all_settings():
    rows = execute_query("SELECT setting_key, setting_value FROM system_settings", fetch_all=True)
    return {r["setting_key"]: r["setting_value"] for r in rows}
# ============================================================
# PARKSPHERE DUAL QR PASS SYSTEM
# ============================================================

def get_booking_pass(booking_id, pass_type):

    pass_type = pass_type.upper()

    return execute_query(
        """
        SELECT * FROM booking_passes
        WHERE booking_id = ? AND pass_type = ?
        """,
        (booking_id, pass_type),
        fetch_one=True
    )


def generate_booking_pass(booking_id, pass_type, qr_dir):

    import qrcode

    pass_type = pass_type.upper()

    if pass_type not in ("ENTRY", "EXIT"):
        raise ValueError("Invalid QR pass type")

    booking = get_booking(booking_id)

    if not booking:
        return None

    existing = get_booking_pass(booking_id, pass_type)

    if existing:
        return existing

    token = secrets.token_hex(32)

    qr_data = (
        f"SMART-PARK:TYPE={pass_type}:"
        f"ID={booking_id}:"
        f"TOKEN={token}"
    )

    os.makedirs(qr_dir, exist_ok=True)

    filename = (
        f"booking_{booking_id}_{pass_type.lower()}.png"
    )

    filepath = os.path.join(qr_dir, filename)
    relative_path = f"qr_codes/{filename}"

    qr = qrcode.QRCode(
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=10,
        border=4
    )

    qr.add_data(qr_data)
    qr.make(fit=True)

    image = qr.make_image(
        fill_color="black",
        back_color="white"
    )

    image.save(filepath)

    execute_query(
        """
        INSERT INTO booking_passes
        (booking_id, pass_type, qr_token, qr_path)
        VALUES (?, ?, ?, ?)
        """,
        (booking_id, pass_type, token, relative_path),
        commit=True
    )

    return get_booking_pass(booking_id, pass_type)

# ============================================================
# BOOKING LIFECYCLE AND PAYMENT TRACKING
# ============================================================

def initialize_booking_lifecycle(
    booking_id, booking_type="NORMAL"
):

    booking_type = booking_type.upper()

    if booking_type not in ("NORMAL", "PREBOOKING"):
        raise ValueError("Invalid booking type")

    execute_query(
        """
        INSERT INTO booking_lifecycle
        (booking_id, booking_type)
        VALUES (?, ?)
        ON CONFLICT(booking_id) DO NOTHING
        """,
        (booking_id, booking_type),
        commit=True
    )

    return get_booking_lifecycle(booking_id)


def get_booking_lifecycle(booking_id):

    return execute_query(
        """
        SELECT * FROM booking_lifecycle
        WHERE booking_id = ?
        """,
        (booking_id,),
        fetch_one=True
    )


def get_total_paid(booking_id):

    result = execute_query(
        """
        SELECT COALESCE(SUM(amount), 0) AS total
        FROM payments
        WHERE booking_id = ?
        AND payment_status = 'Success'
        """,
        (booking_id,),
        fetch_one=True
    )

    return round(float(result["total"]), 2)

# ============================================================
# ENTRY AND EXIT LIFECYCLE VERIFICATION
# ============================================================

def check_exit_eligibility(booking_id):

    booking = get_booking(booking_id)

    if not booking:
        return False, "Booking not found"

    if booking["booking_status"] != "Active":
        return False, "Booking is not active"

    lifecycle = get_booking_lifecycle(booking_id)

    if not lifecycle:
        return False, "Booking lifecycle not found"

    if not lifecycle["actual_entry_at"]:
        return False, "Entry not verified"

    if not lifecycle["parked_at"]:
        return False, "Vehicle parking not detected"

    if not lifecycle["vacated_at"]:
        return False, "Vehicle has not vacated the slot"

    if lifecycle["actual_exit_at"]:
        return False, "Vehicle already checked out"

    fare = calculate_exit_fare(booking_id)

    if not fare:
        return False, "Unable to calculate fare"

    if fare["balance_due"] > 0:
        return False, "Outstanding payment required"

    return True, "Exit eligibility verified"


# ============================================================
# ATOMIC ENTRY QR VERIFICATION
# ============================================================

def verify_entry_pass(booking_id, received_token):

    import hmac

    conn = get_connection()

    try:
        conn.execute("BEGIN IMMEDIATE")

        booking = conn.execute(
            """
            SELECT b.*, l.booking_type,
                   l.actual_entry_at, s.slot_number
            FROM bookings b
            JOIN booking_lifecycle l
                ON b.booking_id = l.booking_id
            JOIN parking_slots s
                ON b.slot_id = s.slot_id
            WHERE b.booking_id = ?
            """,
            (booking_id,)
        ).fetchone()

        if not booking:
            return False, "Booking not found"

        if booking["booking_status"] != "Confirmed":
            return False, "Booking is not eligible for entry"

        if booking["actual_entry_at"]:
            return False, "Entry already recorded"

        qr_pass = conn.execute(
            """
            SELECT * FROM booking_passes
            WHERE booking_id = ?
            AND pass_type = 'ENTRY'
            """,
            (booking_id,)
        ).fetchone()

        if not qr_pass:
            return False, "Entry QR not found"

        if qr_pass["used_at"] or qr_pass["revoked_at"]:
            return False, "Entry QR is no longer valid"

        if not isinstance(received_token, str):
            return False, "Invalid QR token"

        if not hmac.compare_digest(
            qr_pass["qr_token"].encode("utf-8"),
            received_token.encode("utf-8")
        ):
            return False, "Invalid QR token"

        paid = conn.execute(
            """
            SELECT COALESCE(SUM(amount), 0) AS total
            FROM payments
            WHERE booking_id = ?
            AND payment_status = 'Success'
            """,
            (booking_id,)
        ).fetchone()

        if round(float(paid["total"]), 2) < round(
            float(booking["amount"]), 2
        ):
            return False, "Payment incomplete"

        now = datetime.now()

        if booking["booking_type"] == "PREBOOKING":

            scheduled_entry = datetime.fromisoformat(
                booking["entry_time"]
            )

            scheduled_exit = datetime.fromisoformat(
                booking["exit_time"]
            )

            if now < scheduled_entry:
                return False, "Prebooking entry time has not started"

            if now >= scheduled_exit:
                return False, "Prebooking period has expired"

        timestamp = now.strftime("%Y-%m-%d %H:%M:%S")

        conn.execute(
            """
            UPDATE booking_passes
            SET used_at = ?
            WHERE pass_id = ?
            """,
            (timestamp, qr_pass["pass_id"])
        )

        conn.execute(
            """
            UPDATE booking_lifecycle
            SET actual_entry_at = ?
            WHERE booking_id = ?
            """,
            (timestamp, booking_id)
        )

        conn.execute(
            """
            UPDATE bookings
            SET booking_status = 'Active',
                entry_time = ?
            WHERE booking_id = ?
            """,
            (timestamp, booking_id)
        )

        conn.execute(
            """
            INSERT INTO parking_history
            (booking_id, action, action_time)
            VALUES (?, ?, ?)
            """,
            (
                booking_id,
                "ENTRY QR verified",
                timestamp
            )
        )

        conn.commit()

        return True, "Entry QR verified successfully"

    except Exception:
        conn.rollback()
        raise

    finally:
        conn.close()

# ============================================================
# ATOMIC EXIT QR VERIFICATION
# ============================================================

def verify_exit_pass(booking_id, received_token):

    import hmac
    import math

    conn = get_connection()

    try:
        conn.execute("BEGIN IMMEDIATE")

        booking = conn.execute(
            """
            SELECT b.*, l.actual_entry_at,
                   l.parked_at, l.vacated_at,
                   l.exit_authorized_at,
                   l.actual_exit_at,
                   s.slot_number
            FROM bookings b
            JOIN booking_lifecycle l
                ON b.booking_id = l.booking_id
            JOIN parking_slots s
                ON b.slot_id = s.slot_id
            WHERE b.booking_id = ?
            """,
            (booking_id,)
        ).fetchone()

        if not booking:
            return False, "Booking not found"

        if booking["booking_status"] != "Active":
            return False, "Booking is not active"

        if not booking["actual_entry_at"]:
            return False, "Entry not verified"

        if not booking["parked_at"]:
            return False, "Vehicle parking not detected"

        if not booking["vacated_at"]:
            return False, "Vehicle has not vacated the slot"

        if booking["actual_exit_at"]:
            return False, "Vehicle already checked out"

        if booking["exit_authorized_at"]:
            return False, "Exit already authorized"

        qr_pass = conn.execute(
            """
            SELECT * FROM booking_passes
            WHERE booking_id = ?
            AND pass_type = 'EXIT'
            """,
            (booking_id,)
        ).fetchone()

        if not qr_pass:
            return False, "Exit QR not found"

        if qr_pass["used_at"] or qr_pass["revoked_at"]:
            return False, "Exit QR is no longer valid"

        if not isinstance(received_token, str):
            return False, "Invalid QR token"

        if not hmac.compare_digest(
            qr_pass["qr_token"].encode("utf-8"),
            received_token.encode("utf-8")
        ):
            return False, "Invalid EXIT QR token"

        # Calculate parking fare
        entry_dt = datetime.fromisoformat(
            booking["actual_entry_at"]
        )

        vacated_dt = datetime.fromisoformat(
            booking["vacated_at"]
        )

        if vacated_dt < entry_dt:
            return False, "Invalid parking timestamps"

        duration_seconds = max(
            (vacated_dt - entry_dt).total_seconds(),
            60
        )

        duration_hours = max(
            1, math.ceil(duration_seconds / 3600)
        )

        rate = conn.execute(
            """
            SELECT setting_value
            FROM system_settings
            WHERE setting_key = 'hourly_rate'
            """
        ).fetchone()

        hourly_rate = (
            float(rate["setting_value"])
            if rate else 30.0
        )

        if not math.isfinite(hourly_rate) or hourly_rate < 0:
            return False, "Invalid hourly rate"

        total_fare = round(
            duration_hours * hourly_rate, 2
        )

        paid = conn.execute(
            """
            SELECT COALESCE(SUM(amount), 0) AS total
            FROM payments
            WHERE booking_id = ?
            AND payment_status = 'Success'
            """,
            (booking_id,)
        ).fetchone()

        already_paid = round(
            float(paid["total"]), 2
        )

        balance_due = round(
            max(0.0, total_fare - already_paid), 2
        )

        if balance_due > 0:
            return False, "Outstanding payment required"

        timestamp = datetime.now().strftime(
            "%Y-%m-%d %H:%M:%S"
        )

        # Mark EXIT QR as consumed
        conn.execute(
            """
            UPDATE booking_passes
            SET used_at = ?
            WHERE pass_id = ?
            """,
            (timestamp, qr_pass["pass_id"])
        )

        # Record exit authorization
        conn.execute(
            """
            UPDATE booking_lifecycle
            SET exit_authorized_at = ?
            WHERE booking_id = ?
            """,
            (timestamp, booking_id)
        )

        # Record verification history
        conn.execute(
            """
            INSERT INTO parking_history
            (booking_id, action, action_time)
            VALUES (?, ?, ?)
            """,
            (
                booking_id,
                "EXIT QR verified",
                timestamp
            )
        )

        conn.commit()

        return True, "Exit QR verified successfully"

    except Exception:
        conn.rollback()
        raise

    finally:
        conn.close()

