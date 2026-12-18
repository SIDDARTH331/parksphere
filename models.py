# ============================================================
# Smart Parking Management System - Data Models & Business Logic
# Author : Siddarth (Integrated for Flask & SQLite/MySQL)
# ============================================================

import os
import config
import re
from decimal import Decimal, ROUND_HALF_UP
from config import WELCOME_BONUS_PAISE
import secrets
import sqlite3
import math
import hmac
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime, timedelta
from database import execute_query, get_connection

# ============================================================
# USER MODULE
# ============================================================

def create_user(username, email, phone, password, role="User"):
    if role != "User":
        raise ValueError("Administrator accounts require private provisioning")
    if not isinstance(password, str) or not 12 <= len(password) <= 128:
        raise ValueError("Password must contain 12–128 characters")
    if not isinstance(phone,str) or not re.fullmatch(r"\+?[0-9]{10,14}",phone.strip()):
        raise ValueError("A valid mobile number is required")
    phone = phone.strip()
    email = email.strip().lower()
    conn = get_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        if conn.execute("SELECT id FROM users WHERE lower(email)=?", (email,)).fetchone():
            return None
        uid = conn.execute("INSERT INTO users(username,email,phone,password,role) VALUES(?,?,?,?, 'User')", (username.strip(),email,phone,generate_password_hash(password))).lastrowid
        conn.execute("INSERT INTO account_security(user_id) VALUES(?)", (uid,))
        conn.execute("INSERT INTO user_wallets(user_id,balance_paise) VALUES(?,?)", (uid,WELCOME_BONUS_PAISE))
        conn.commit()
        return get_user(uid)
    finally:
        conn.close()


def login_user(email, password):
    row = execute_query("SELECT u.*, COALESCE(a.is_active,1) AS is_active FROM users u LEFT JOIN account_security a ON a.user_id=u.id WHERE lower(u.email)=?", (email.strip().lower(),), fetch_one=True)
    if not row or not row['is_active'] or not _password_matches(row['password'], password):
        return None
    return get_user(row['id'])


def get_user(user_id):
    return execute_query("SELECT u.id,u.username,u.email,u.phone,u.role,u.created_at,(SELECT balance_paise/100.0 FROM user_wallets WHERE user_id=u.id) AS wallet_balance,COALESCE(a.session_version,1) AS session_version FROM users u LEFT JOIN account_security a ON a.user_id=u.id WHERE u.id=? AND COALESCE(a.is_active,1)=1", (user_id,), fetch_one=True)


def update_user(user_id, username, email, phone, role=None):
    if role is not None:
        raise ValueError("Role changes are not permitted")
    conn = get_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        email = email.strip().lower()
        if conn.execute("SELECT id FROM users WHERE lower(email)=? AND id<>?", (email,user_id)).fetchone():
            raise ValueError("Email already registered")
        conn.execute("UPDATE users SET username=?,email=?,phone=? WHERE id=?", (username.strip(),email,phone,user_id))
        conn.commit()
    finally:
        conn.close()
    return get_user(user_id)


def change_password(user_id, old_password, new_password):
    if not isinstance(new_password,str) or not 12 <= len(new_password) <= 128:
        return False
    conn = get_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        row=conn.execute("SELECT password FROM users WHERE id=?",(user_id,)).fetchone()
        if not row or not _password_matches(row['password'],old_password):
            return False
        conn.execute("UPDATE users SET password=? WHERE id=?",(generate_password_hash(new_password),user_id))
        conn.execute("INSERT INTO account_security(user_id,session_version,password_changed_at) VALUES(?,2,CURRENT_TIMESTAMP) ON CONFLICT(user_id) DO UPDATE SET session_version=session_version+1,password_changed_at=CURRENT_TIMESTAMP",(user_id,))
        conn.commit()
        return True
    finally:
        conn.close()


# ============================================================
# PARKING SLOT MODULE
# ============================================================

def get_available_slots():
    expire_sensor_state()
    query = "SELECT * FROM parking_slots WHERE status = 'Available' ORDER BY slot_number ASC"
    return execute_query(query, fetch_all=True)


def get_all_slots():
    expire_sensor_state()
    query = "SELECT * FROM parking_slots ORDER BY slot_number ASC"
    return execute_query(query, fetch_all=True)


def get_slot_by_id(slot_id):
    expire_sensor_state()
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
    booking_type="NORMAL",
    vehicle_type="Standard"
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

        expire_sensor_state(conn)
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

        duration = math.ceil((datetime.fromisoformat(exit_time)-datetime.fromisoformat(entry_time)).total_seconds()/3600)
        if not 1 <= duration <= 24 or not math.isfinite(float(amount)) or float(amount)<0:
            raise ValueError("Invalid booking duration or amount")
        conn.execute("INSERT INTO booking_details(booking_id,vehicle_type,scheduled_entry_at,scheduled_exit_at,duration_hours,hourly_rate) VALUES(?,?,?,?,?,?)", (booking_id,vehicle_type,entry_time,exit_time,duration,float(amount)/duration))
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

        debit_wallet(conn,user_id,booking_id,amount)
        issue_pass_in_transaction(conn,booking_id,"ENTRY")
        if booking_type == "PREBOOKING":
            issue_pass_in_transaction(conn,booking_id,"EXIT")
        conn.commit()

        return booking_id

    except Exception:
        conn.rollback()
        raise

    finally:
        conn.close()

def cancel_booking(booking_id, user_id):
    from database import transaction
    with transaction() as conn:
        row=conn.execute("SELECT b.*,l.actual_entry_at FROM bookings b JOIN booking_lifecycle l USING(booking_id) WHERE b.booking_id=? AND b.user_id=?",(booking_id,user_id)).fetchone()
        if not row or row['booking_status']!='Confirmed' or row['actual_entry_at']:
            raise ValueError('Only your own unentered confirmed booking can be cancelled')
        refund=conn.execute("SELECT COALESCE(SUM(w.amount_paise),0) FROM wallet_debits w JOIN payments p USING(payment_id) WHERE p.booking_id=? AND w.user_id=? AND p.payment_status='Success'",(booking_id,user_id)).fetchone()[0]
        if conn.execute("SELECT 1 FROM payments p LEFT JOIN wallet_debits w USING(payment_id) WHERE p.booking_id=? AND p.payment_status='Success' AND w.payment_id IS NULL",(booking_id,)).fetchone():
            raise ValueError('Legacy non-wallet payment requires separate review')
        if refund and conn.execute('UPDATE user_wallets SET balance_paise=balance_paise+? WHERE user_id=?',(refund,user_id)).rowcount!=1:
            raise ValueError('Wallet unavailable')
        conn.execute("UPDATE payments SET payment_status='Refunded' WHERE booking_id=? AND payment_status='Success'",(booking_id,))
        conn.execute("UPDATE bookings SET booking_status='Cancelled' WHERE booking_id=?",(booking_id,))
        conn.execute("UPDATE booking_passes SET revoked_at=CURRENT_TIMESTAMP WHERE booking_id=?",(booking_id,))
        conn.execute("INSERT INTO parking_history(booking_id,action) VALUES(?,?)",(booking_id,f'Cancelled; wallet refund INR {refund/100:.2f}'))
        refresh_slot(conn,row['slot_id'])
        return refund/100


def get_booking(booking_id):
    query = """
    SELECT b.*, u.username, u.email, u.phone, s.slot_number, s.slot_type, (SELECT booking_type FROM booking_lifecycle WHERE booking_id=b.booking_id) AS booking_type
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
    LEFT JOIN payments p ON p.payment_id = (SELECT MAX(p2.payment_id) FROM payments p2 WHERE p2.booking_id=b.booking_id)
    ORDER BY b.booking_id DESC
    LIMIT ?
    """
    return execute_query(query, (limit,), fetch_all=True)


def get_user_bookings(user_id):
    query = """
    SELECT b.*, s.slot_number, s.slot_type, p.payment_status, p.payment_method, (SELECT booking_type FROM booking_lifecycle WHERE booking_id=b.booking_id) AS booking_type
    FROM bookings b
    LEFT JOIN parking_slots s ON b.slot_id = s.slot_id
    LEFT JOIN payments p ON p.payment_id = (SELECT MAX(p2.payment_id) FROM payments p2 WHERE p2.booking_id=b.booking_id)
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
    # Legacy callers must migrate to the independent pass API.
    return generate_booking_pass(booking_id, "ENTRY", qr_dir)


def get_qr(booking_id):
    query = "SELECT * FROM qr_codes WHERE booking_id = ? ORDER BY qr_id DESC LIMIT 1"
    return execute_query(query, (booking_id,), fetch_one=True)


# ============================================================
# PARKING ENTRY / EXIT
# ============================================================

def vehicle_entry(booking_id):
    return False  # Legacy direct entry disabled.


def update_slot_by_number(slot_number, status, distance_cm=None):
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    if distance_cm is not None:
        query = "UPDATE parking_slots SET status = ?, distance_cm = ?, last_sensor_update = ? WHERE slot_number = ?"
        execute_query(query, (status, float(distance_cm), now, slot_number), commit=True)
    else:
        query = "UPDATE parking_slots SET status = ?, last_sensor_update = ? WHERE slot_number = ?"
        execute_query(query, (status, now, slot_number), commit=True)
    return True


def record_sensor_reading(slot_number, distance_cm, status, conn=None):
    if status == "Unknown":
        if distance_cm is not None:
            return False
    elif status in ("Occupied", "Available"):
        try:
            if isinstance(distance_cm, bool):
                return False
            distance_cm = float(distance_cm)
        except (TypeError, ValueError):
            return False
        if not config.SENSOR_MIN_DISTANCE_CM <= distance_cm <= config.SENSOR_MAX_DISTANCE_CM:
            return False
        if status != ("Occupied" if distance_cm <= config.SENSOR_THRESHOLD_CM else "Available"):
            return False
    else:
        return False

    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    own_connection = conn is None
    if own_connection:
        conn = get_connection()

    try:
        if own_connection:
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

        if status != "Unknown":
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

        if booking and status != "Unknown":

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

        conn.execute("INSERT INTO slot_sensor_state(slot_id,physical_status,distance_cm,last_update,source) VALUES(?,?,?,?,?) ON CONFLICT(slot_id) DO UPDATE SET physical_status=excluded.physical_status,distance_cm=excluded.distance_cm,last_update=excluded.last_update,source=excluded.source",(slot['slot_id'],status,distance_cm,now,config.SENSOR_SOURCE))
        refresh_slot(conn,slot['slot_id'])
        if own_connection:
            conn.commit()
        return True

    except Exception:
        if own_connection:
            conn.rollback()
        raise

    finally:
        if own_connection:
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
    return False  # Legacy direct exit disabled.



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
        detail = execute_query("SELECT hourly_rate FROM booking_details WHERE booking_id=?", (booking_id,), fetch_one=True)
        hourly_rate = float(detail["hourly_rate"] if detail and detail["hourly_rate"] is not None else get_setting("hourly_rate", 30.0))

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


def get_history(limit=50, user_id=None):
    query = """
    SELECT h.*, b.user_id, b.vehicle_number, s.slot_number
    FROM parking_history h
    LEFT JOIN bookings b ON h.booking_id = b.booking_id
    LEFT JOIN parking_slots s ON b.slot_id = s.slot_id
    WHERE (? IS NULL OR b.user_id = ?)
    ORDER BY h.history_id DESC
    LIMIT ?
    """
    return execute_query(query, (user_id, user_id, limit), fetch_all=True)


# ============================================================
# REPORTS & STATS
# ============================================================

def get_dashboard_stats():
    expire_sensor_state()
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
        stats["most_used_slot"] = None

    stats["pending_payments"] = execute_query("SELECT COUNT(*) as c FROM bookings b LEFT JOIN payments p ON p.payment_id = (SELECT MAX(p2.payment_id) FROM payments p2 WHERE p2.booking_id=b.booking_id) WHERE p.payment_id IS NULL", fetch_one=True)["c"] or 0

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

def verify_entry_pass(booking_id, received_token, cycle_id=None):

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

        if not fresh_empty_sensor(conn, booking["slot_id"]):
            return False, "Slot sensor must report fresh, empty status"
        if not config.SIMULATION_MODE:
            if not cycle_id:
                return False, "Dedicated hardware scanner required"
            if conn.execute("SELECT 1 FROM prototype_gate_cycles WHERE state='PENDING'").fetchone():
                return False, "Another gate cycle is pending administrator review or completion"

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

        if not config.SIMULATION_MODE:
            conn.execute("INSERT INTO prototype_gate_cycles(cycle_id,booking_id,pass_type,created_at) VALUES(?,?,?,?)", (cycle_id,booking_id,"ENTRY",timestamp))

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

def verify_exit_pass(booking_id, received_token, cycle_id=None):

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

        if not fresh_empty_sensor(conn, booking["slot_id"]):
            return False, "Slot sensor must report fresh, empty status"
        if not config.SIMULATION_MODE:
            if not cycle_id:
                return False, "Dedicated hardware scanner required"
            if conn.execute("SELECT 1 FROM prototype_gate_cycles WHERE state='PENDING'").fetchone():
                return False, "Another gate cycle is pending administrator review or completion"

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

        detail = conn.execute("SELECT hourly_rate FROM booking_details WHERE booking_id=?", (booking_id,)).fetchone()
        hourly_rate = float(detail["hourly_rate"] if detail and detail["hourly_rate"] is not None else (rate["setting_value"] if rate else 30.0))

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

        if config.SIMULATION_MODE:
            # No physical movement in simulation; the verified exit completes the demo.
            conn.execute("UPDATE booking_lifecycle SET actual_exit_at=? WHERE booking_id=?", (timestamp,booking_id))
            conn.execute("UPDATE bookings SET booking_status='Completed',exit_time=? WHERE booking_id=?", (timestamp,booking_id))
            refresh_slot(conn,booking["slot_id"])
        else:
            conn.execute("INSERT INTO prototype_gate_cycles(cycle_id,booking_id,pass_type,created_at) VALUES(?,?,?,?)", (cycle_id,booking_id,"EXIT",timestamp))

        conn.commit()

        return True, "Exit QR verified successfully"

    except Exception:
        conn.rollback()
        raise

    finally:
        conn.close()



# Account and site-sharing integration

def _password_matches(stored, supplied):
    # Legacy plaintext accounts must be migrated by the private setup process.
    if not isinstance(stored,str) or not isinstance(supplied,str):
        return False
    if not stored.startswith(("scrypt:", "pbkdf2:")):
        return False
    try:
        return check_password_hash(stored,supplied)
    except (ValueError, TypeError):
        return False


def create_site_request(user_id, data):
    """Store a proposal, not a lease agreement. Route must authenticate owner."""
    kind = data.get("request_type")
    if kind not in ("LAND_LEASE", "EXISTING_STATION") or data.get("consent") is not True:
        raise ValueError("Invalid request type or missing consent")
    def required(key, limit):
        value = str(data.get(key) or "").strip()
        if not value or len(value)>limit:
            raise ValueError("Invalid " + key)
        return value
    def number(key, low, high):
        value=float(data[key])
        if not math.isfinite(value) or not low<=value<=high:
            raise ValueError("Invalid " + key)
        return value
    lat=number("latitude",-90,90)
    lon=number("longitude",-180,180)
    land=kind=="LAND_LEASE"
    years=number("lease_years",1,5) if land else None
    capacity=number("parking_capacity",1,100000) if not land else None
    if land and years not in (1,2,3,5) or capacity is not None and not capacity.is_integer():
        raise ValueError("Invalid lease duration or capacity")
    description="\n".join(str(data.get(k) or "")[:1000] for k in ("ownership","road_access","notes"))
    return execute_query("""INSERT INTO site_requests(user_id,request_type,property_name,owner_name,contact_phone,address,city,state,pincode,latitude,longitude,land_area,lease_duration_years,expected_annual_rent,parking_capacity,hourly_rate,operating_hours,description) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", (user_id,kind,required("property_name",150),required("owner_name",100),str(data.get("contact_number") or "")[:20],required("address",1000),required("city",100),required("state",100),required("pincode",10),lat,lon,number("land_area_sqft",1,1e9) if land else None,years,number("proposed_annual_rent",0,1e12) if land else None,capacity,number("hourly_rate",0,1e6) if not land else None,required("operating_hours",100) if not land else None,description),commit=True)


def get_site_requests(user_id=None):
    return execute_query("""SELECT r.*,r.contact_phone AS contact_number,r.land_area AS land_area_sqft,r.lease_duration_years AS lease_years,r.expected_annual_rent AS proposed_annual_rent,r.description AS notes FROM site_requests r WHERE (? IS NULL OR r.user_id=?) ORDER BY r.request_id DESC""",(user_id,user_id),fetch_all=True)


def review_site_request(request_id, admin_id, status, admin_remarks="", is_operational=False):
    if status not in ("APPROVED","REJECTED") or not isinstance(admin_remarks,str) or len(admin_remarks)>2000 or (status=="REJECTED" and not admin_remarks.strip()):
        raise ValueError("Invalid review")
    conn=get_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        admin=conn.execute("SELECT u.role FROM users u LEFT JOIN account_security a ON a.user_id=u.id WHERE u.id=? AND COALESCE(a.is_active,1)=1",(admin_id,)).fetchone()
        if not admin or admin['role']!='Admin':
            raise PermissionError("Administrator required")
        row=conn.execute("SELECT * FROM site_requests WHERE request_id=? AND status='PENDING'",(request_id,)).fetchone()
        if not row:
            return False
        operational=int(is_operational is True and status=='APPROVED' and row['request_type']=='EXISTING_STATION')
        conn.execute("UPDATE site_requests SET status=?,admin_remarks=?,reviewed_by=?,reviewed_at=CURRENT_TIMESTAMP,updated_at=CURRENT_TIMESTAMP,is_operational=? WHERE request_id=?",(status,admin_remarks,admin_id,operational,request_id))
        conn.execute("INSERT INTO site_request_history(request_id,actor_id,action,previous_status,new_status,remarks) VALUES(?,?,'REVIEW','PENDING',?,?)",(request_id,admin_id,status,admin_remarks))
        conn.commit()
        return True
    finally:
        conn.close()


def get_approved_stations():
    return execute_query("SELECT * FROM approved_parking_stations ORDER BY city,property_name",fetch_all=True)


def get_user_stats(user_id):
    return execute_query("""SELECT (SELECT COUNT(*) FROM bookings WHERE user_id=? AND booking_status IN ('Confirmed','Active')) AS active_bookings,(SELECT COALESCE(SUM(p.amount),0) FROM payments p JOIN bookings b ON b.booking_id=p.booking_id WHERE b.user_id=? AND p.payment_status='Success') AS total_paid,(SELECT COUNT(*) FROM site_requests WHERE user_id=?) AS site_requests""",(user_id,user_id,user_id),fetch_one=True)


class InsufficientWallet(ValueError):
    pass

def debit_wallet(conn, user_id, booking_id, amount):
    paise = int((Decimal(str(amount))*100).quantize(Decimal('1'), rounding=ROUND_HALF_UP))
    if paise < 0: raise ValueError('Invalid charge')
    if not paise: return None
    changed = conn.execute('UPDATE user_wallets SET balance_paise=balance_paise-? WHERE user_id=? AND balance_paise>=?', (paise,user_id,paise)).rowcount
    if changed != 1: raise InsufficientWallet('Insufficient demo wallet balance')
    pid = conn.execute("INSERT INTO payments(booking_id,amount,payment_method,payment_status) VALUES(?,?,'WALLET','Success')",(booking_id,paise/100)).lastrowid
    conn.execute('INSERT INTO wallet_debits(payment_id,user_id,amount_paise) VALUES(?,?,?)',(pid,user_id,paise))
    return pid

def issue_pass_in_transaction(conn, booking_id, pass_type):
    # Download endpoint renders the stored token directly; no disk image needed.
    conn.execute('INSERT OR IGNORE INTO booking_passes(booking_id,pass_type,qr_token,qr_path) VALUES(?,?,?,?)',(booking_id,pass_type,secrets.token_hex(32),'generated-on-download'))


def fresh_empty_sensor(conn, slot_id):
    cutoff = (datetime.now()-timedelta(seconds=config.HARDWARE_OFFLINE_TIMEOUT)).strftime('%Y-%m-%d %H:%M:%S')
    return bool(conn.execute("SELECT 1 FROM slot_sensor_state WHERE slot_id=? AND physical_status='Available' AND last_update>=? AND source=?", (slot_id,cutoff,config.SENSOR_SOURCE)).fetchone())


def expire_sensor_state(conn=None):
    cutoff=(datetime.now()-timedelta(seconds=config.HARDWARE_OFFLINE_TIMEOUT)).strftime('%Y-%m-%d %H:%M:%S')
    sql="""UPDATE parking_slots SET status='Unknown' WHERE status!='Unknown' AND NOT EXISTS
        (SELECT 1 FROM slot_sensor_state s WHERE s.slot_id=parking_slots.slot_id AND s.last_update>=? AND s.source=?)"""
    if conn is not None:
        conn.execute(sql,(cutoff,config.SENSOR_SOURCE))
    else:
        execute_query(sql,(cutoff,config.SENSOR_SOURCE),commit=True)


def refresh_slot(conn,slot_id):
    cutoff=(datetime.now()-timedelta(seconds=config.HARDWARE_OFFLINE_TIMEOUT)).strftime('%Y-%m-%d %H:%M:%S')
    sensor=conn.execute('SELECT * FROM slot_sensor_state WHERE slot_id=?',(slot_id,)).fetchone()
    status='Unknown'
    if sensor and sensor['source']==config.SENSOR_SOURCE and sensor['last_update'] and sensor['last_update']>=cutoff:
        status=sensor['physical_status']
        if status=='Available' and conn.execute("SELECT 1 FROM bookings WHERE slot_id=? AND booking_status IN ('Confirmed','Active')",(slot_id,)).fetchone():
            status='Reserved'
    conn.execute('UPDATE parking_slots SET status=? WHERE slot_id=?',(status,slot_id))


def finish_gate_cycle(cycle_id, completed):
    """Record controller command result, not proof of vehicle passage."""
    from database import transaction
    with transaction() as conn:
        cycle=conn.execute("SELECT c.*,b.slot_id,b.vehicle_number FROM prototype_gate_cycles c JOIN bookings b USING(booking_id) WHERE cycle_id=?",(cycle_id,)).fetchone()
        if not cycle:
            raise ValueError("Unknown cycle")
        state="COMPLETE" if completed else "FAILED"
        if cycle["state"]==state:
            return True  # Safe retry after a lost acknowledgement.
        if cycle["state"]!="PENDING":
            raise ValueError("Gate result already recorded")
        now=datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        conn.execute("UPDATE prototype_gate_cycles SET state=?,finished_at=? WHERE cycle_id=?",(state,now,cycle_id))
        conn.execute("INSERT INTO gate_events(gate_type,booking_id,vehicle_number,action,method,triggered_at) VALUES(?,?,?,?,?,?)",
                     (cycle["pass_type"],cycle["booking_id"],cycle["vehicle_number"],"PROTOTYPE_CYCLE_"+state,"RPI_CAMERA",now))
        conn.execute("INSERT INTO parking_history(booking_id,action,action_time) VALUES(?,?,?)",(cycle["booking_id"],"Prototype gate command "+state,now))
        if completed and cycle["pass_type"]=="EXIT":
            # Academic model: completion of the commanded exit cycle stands in for passage.
            # Only release the slot if its independent sensor confirms it is empty.
            if fresh_empty_sensor(conn,cycle["slot_id"]):
                conn.execute("UPDATE booking_lifecycle SET actual_exit_at=? WHERE booking_id=?",(now,cycle["booking_id"]))
                conn.execute("UPDATE bookings SET booking_status='Completed',exit_time=? WHERE booking_id=?",(now,cycle["booking_id"]))
                refresh_slot(conn,cycle["slot_id"])
            else:
                conn.execute("INSERT INTO parking_history(booking_id,action) VALUES(?,?)",(cycle["booking_id"],"Exit requires administrator review: slot reading unavailable or occupied"))
        return True


def clear_test_data(admin_id):
    from database import transaction, backup_database
    from pathlib import Path
    # Both databases are demo-only; physical-mode reset also requires fresh empty sensors.
    backup=Path(config.BACKUP_FOLDER)/('before-reset-'+secrets.token_hex(8)+'.db')
    with transaction() as conn:
        cutoff=(datetime.now()-timedelta(seconds=config.HARDWARE_OFFLINE_TIMEOUT)).strftime('%Y-%m-%d %H:%M:%S')
        if conn.execute("SELECT 1 FROM prototype_gate_cycles WHERE state='PENDING'").fetchone():
            raise ValueError('Reset blocked while a gate cycle is pending')
        if conn.execute("SELECT 1 FROM parking_slots p LEFT JOIN slot_sensor_state s USING(slot_id) WHERE s.physical_status IS NULL OR s.physical_status!='Available' OR s.last_update IS NULL OR s.last_update<? OR s.source!=?",(cutoff,config.SENSOR_SOURCE)).fetchone():
            raise ValueError('Reset requires fresh empty readings for every slot')
        # Hold the write reservation so the backup matches the data about to be reset.
        backup_database(backup)
        for table in ('prototype_gate_cycles','payment_requests','wallet_debits','booking_passes','qr_codes','parking_history','gate_events','booking_details','booking_lifecycle','payments','bookings','sensor_telemetry'):
            conn.execute('DELETE FROM '+table)
        conn.execute('UPDATE user_wallets SET balance_paise=?',(WELCOME_BONUS_PAISE,))
        conn.execute("UPDATE slot_sensor_state SET physical_status='Unknown',last_update=NULL,distance_cm=NULL")
        conn.execute("UPDATE parking_slots SET status='Unknown',last_sensor_update=NULL,distance_cm=NULL")
        conn.execute("INSERT INTO admin_audit_logs(admin_id,action,details) VALUES(?,'CLEAR_TEST_DATA',?)",(admin_id,backup.name))
    return backup.name
