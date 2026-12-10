# ============================================================
# Smart Parking Management System - Web Server & REST API
# Built with Flask, SQLite, and Real-time Telemetry
# ============================================================

import os
import re
import hmac
from datetime import datetime, timedelta
from flask import Flask, render_template, request, jsonify, session, redirect, url_for, send_file
from io import BytesIO
import qrcode

import database
import models
import seed_data
import config

from waitress import serve

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY") or os.urandom(32)

QR_FOLDER = str(config.QR_FOLDER)
os.makedirs(QR_FOLDER, exist_ok=True)

# Initialize database schema and default seeds on boot
with app.app_context():
    seed_data.init_db()


def get_current_user():
    user_id = session.get("user_id")

    if not user_id:
        return None

    return models.get_user(user_id)



@app.before_request
def protect_routes():

    public_endpoints = {
        "index",
        "login",
        "api_login",
        "static"
    }

    hardware_paths = {
        "/api/sensors/update",
        "/api/gate/poll",
        "/api/rpi/entry-gate-poll",
        "/api/gate/exit-poll",
        "/api/rpi/exit-gate-poll",
        "/api/rpi/camera-scan",
        "/api/rpi/exit-trigger"
    }

    if request.endpoint is None:
        return None

    if request.endpoint in public_endpoints:
        return None

    if request.path in hardware_paths:

        received_key = request.headers.get(
            "X-Hardware-Key", ""
        )

        expected_key = config.HARDWARE_API_KEY

        if (
            expected_key
            and request.remote_addr == "127.0.0.1"
            and hmac.compare_digest(
                received_key.encode("utf-8"),
                expected_key.encode("utf-8")
            )
        ):
            return None

        return jsonify({
            "success": False,
            "error": "Hardware authentication failed"
        }), 403

    user = get_current_user()

    if user:

        if request.path == "/api/gate/scan":
            if user.get("role") != "admin":
                return jsonify({
                    "success": False,
                    "error": "Scanner access denied"
                }), 403

        return None

    if request.path.startswith("/api/"):
        return jsonify({
            "success": False,
            "error": "Authentication required"
        }), 401

    return redirect(url_for("login"))



# ============================================================
# WEB PAGE ROUTES
# ============================================================

@app.route("/")
def index():
    return render_template("index.html")

@app.route("/login")
def login():
    return render_template("login.html")

@app.route("/logout")
def logout():
    return render_template("logout.html")

@app.route("/home")
def home():
    user = get_current_user()
    stats = models.get_dashboard_stats()
    return render_template("home.html", user=user, stats=stats)

@app.route("/dashboard")
def dashboard():
    user = get_current_user()
    stats = models.get_dashboard_stats()
    recent = models.get_recent_bookings(8)
    slots = models.get_all_slots()
    return render_template("dashboard.html", user=user, stats=stats, recent_bookings=recent, slots=slots)

@app.route("/slotbooking")
@app.route("/booking")
def slotbooking():
    user = get_current_user()
    available_slots = models.get_available_slots()
    all_slots = models.get_all_slots()
    hourly_rate = int(models.get_setting("hourly_rate", 30))
    return render_template("slotbooking.html", user=user, available_slots=available_slots, all_slots=all_slots, hourly_rate=hourly_rate)

@app.route("/parking")
def parking():
    user = get_current_user()
    slots = models.get_all_slots()
    return render_template("parking.html", user=user, slots=slots)

@app.route("/payment")
def payment():
    user = get_current_user()
    booking_id = request.args.get("booking_id")
    booking = None
    if booking_id:
        booking = models.get_booking(int(booking_id))
    if not booking:
        # Fallback to most recent booking
        recent = models.get_recent_bookings(1)
        if recent:
            booking = models.get_booking(recent[0]["booking_id"])
    return render_template("payment.html", user=user, booking=booking)

@app.route("/qr")
def qr():
    user = get_current_user()
    booking_id = request.args.get("booking_id")
    booking = None
    if booking_id:
        booking = models.get_booking(int(booking_id))
    if not booking:
        recent = models.get_recent_bookings(1)
        if recent:
            booking = models.get_booking(recent[0]["booking_id"])

    qr_info = None
    if booking:
        qr_info = models.get_qr(booking["booking_id"])

    return render_template("qr.html", user=user, booking=booking, qr_info=qr_info)

@app.route("/history")
def history():
    user = get_current_user()
    logs = models.get_history(50)
    return render_template("history.html", user=user, history_logs=logs)

@app.route("/reports")
def reports():
    user = get_current_user()
    rep = models.get_reports()
    return render_template("reports.html", user=user, reports=rep)

@app.route("/customer-care")
def customer_care():
    user = get_current_user()
    return render_template("customer-care.html", user=user)

@app.route("/settings")
@app.route("/setting2")
def settings():
    user = get_current_user()
    settings_dict = models.get_all_settings()
    return render_template("settings.html", user=user, settings=settings_dict)

# Global flags for Raspberry Pi Hardware Barrier Gate Polling
rpi_entry_gate_open = False     # Entry Gate Servo (Raspberry Pi GPIO 18)
rpi_exit_gate_open = False      # Exit Gate Servo (Raspberry Pi GPIO 13)

@app.route("/scan")
def scan():
    user = get_current_user()
    return render_template("scan.html", user=user)

@app.route("/exit")
def exit_kiosk():
    user = get_current_user()
    active_bookings = models.execute_query(
        "SELECT b.*, s.slot_number FROM bookings b JOIN parking_slots s ON b.slot_id = s.slot_id WHERE b.booking_status = 'Active' ORDER BY b.booking_id DESC",
        fetch_all=True
    )
    return render_template("exit.html", user=user, active_bookings=active_bookings)

# ============================================================
# RESTFUL JSON APIS
# ============================================================

@app.route("/api/login", methods=["POST"])
def api_login():
    data = request.get_json() or {}
    email = data.get("email", "").strip()
    password = data.get("password", "").strip()

    user = models.login_user(email, password)
    if user:
        session["user_id"] = user["id"]
        return jsonify({"success": True, "user": {"id": user["id"], "username": user["username"], "role": user["role"]}})
    return jsonify({"success": False, "error": "Invalid email or password."}), 401

@app.route("/api/logout", methods=["POST"])
def api_logout():
    session.clear()
    return jsonify({"success": True})

@app.route("/api/slots", methods=["GET"])
def api_slots():
    slots = models.get_all_slots()
    return jsonify({"slots": slots})


@app.route("/api/book-slot", methods=["POST"])
def api_book_slot():

    data = request.get_json(silent=True) or {}

    user = get_current_user()

    if not user:
        return jsonify({
            "success": False,
            "error": "Authentication required"
        }), 401

    vehicle_number = str(
        data.get("vehicle_number") or ""
    ).strip().upper()

    try:
        slot_id = int(data.get("slot_id"))
        duration = int(data.get("duration_hours", 2))
    except (TypeError, ValueError):
        return jsonify({
            "success": False,
            "error": "Invalid slot or duration"
        }), 400

    if not vehicle_number or not 1 <= duration <= 24:
        return jsonify({
            "success": False,
            "error": "Invalid vehicle number or duration"
        }), 400

    now = datetime.now()
    requested_entry = data.get("entry_time")

    booking_type = "NORMAL"
    entry_dt = now

    if requested_entry:
        try:
            entry_dt = datetime.fromisoformat(
                requested_entry
            )

            if entry_dt.tzinfo is not None:
                raise ValueError("Use local time")

            if entry_dt > now:
                booking_type = "PREBOOKING"
            else:
                entry_dt = now

        except (TypeError, ValueError):
            return jsonify({
                "success": False,
                "error": "Invalid entry date or time"
            }), 400

    exit_dt = entry_dt + timedelta(hours=duration)

    entry_time = entry_dt.strftime(
        "%Y-%m-%d %H:%M:%S"
    )

    exit_time = exit_dt.strftime(
        "%Y-%m-%d %H:%M:%S"
    )

    slot = models.get_slot_by_id(slot_id)

    if not slot or slot["status"] != "Available":
        return jsonify({
            "success": False,
            "error": "Selected slot is unavailable"
        }), 409

    hourly_rate = float(
        models.get_setting("hourly_rate", 30)
    )

    amount = round(duration * hourly_rate, 2)

    try:
        booking_id = models.create_booking(
            user_id=user["id"],
            slot_id=slot_id,
            vehicle_number=vehicle_number,
            entry_time=entry_time,
            exit_time=exit_time,
            amount=amount,
            booking_type=booking_type
        )

    except ValueError as e:
        return jsonify({
            "success": False,
            "error": str(e)
        }), 409

    return jsonify({
        "success": True,
        "booking_id": booking_id,
        "booking_type": booking_type,
        "amount": amount,
        "entry_time": entry_time,
        "exit_time": exit_time
    })


@app.route("/api/payment", methods=["POST"])
def api_payment():

    data = request.get_json(silent=True) or {}
    user = get_current_user()

    if not user:
        return jsonify({
            "success": False,
            "error": "Authentication required"
        }), 401

    try:
        booking_id = int(data.get("booking_id"))
    except (TypeError, ValueError):
        return jsonify({
            "success": False,
            "error": "Invalid booking ID"
        }), 400

    booking = models.get_booking(booking_id)

    if not booking:
        return jsonify({
            "success": False,
            "error": "Booking not found"
        }), 404

    if booking["user_id"] != user["id"]:
        return jsonify({
            "success": False,
            "error": "Access denied"
        }), 403

    if booking["booking_status"] != "Confirmed":
        return jsonify({
            "success": False,
            "error": "Booking is not eligible for initial payment"
        }), 409

    lifecycle = models.get_booking_lifecycle(booking_id)

    if not lifecycle:
        return jsonify({
            "success": False,
            "error": "Booking lifecycle not found"
        }), 409

    booking_type = lifecycle["booking_type"]

    required_amount = float(booking["amount"])
    already_paid = models.get_total_paid(booking_id)

    balance = round(
        max(0.0, required_amount - already_paid), 2
    )

    payment_id = None

    # Record simulated payment for demonstration only
    if balance > 0:

        payment_id = models.make_payment(
            booking_id,
            balance,
            payment_method="DEMO",
            payment_status="Success"
        )

    # Generate entry QR
    entry_pass = models.generate_booking_pass(
        booking_id,
        "ENTRY",
        QR_FOLDER
    )

    exit_pass = None

    # Prebooking receives both QR passes
    if booking_type == "PREBOOKING":

        exit_pass = models.generate_booking_pass(
            booking_id,
            "EXIT",
            QR_FOLDER
        )

    return jsonify({
        "success": True,
        "demo_payment": True,
        "payment_id": payment_id,
        "booking_id": booking_id,
        "booking_type": booking_type,
        "amount_paid": balance,
        "entry_qr": entry_pass["qr_path"],
        "exit_qr": (
            exit_pass["qr_path"]
            if exit_pass else None
        ),
        "message": "Demo payment completed successfully"
    })


@app.route("/api/generate-qr/<int:booking_id>", methods=["GET"])
def api_generate_qr(booking_id):

    user = get_current_user()
    booking = models.get_booking(booking_id)

    if not user:
        return jsonify({
            "success": False,
            "error": "Authentication required"
        }), 401

    if not booking:
        return jsonify({
            "success": False,
            "error": "Booking not found"
        }), 404

    if booking["user_id"] != user["id"]:
        return jsonify({
            "success": False,
            "error": "Access denied"
        }), 403

    passes = {}

    for pass_type in ("ENTRY", "EXIT"):

        qr_pass = models.get_booking_pass(
            booking_id, pass_type
        )

        if (
            qr_pass
            and not qr_pass["used_at"]
            and not qr_pass["revoked_at"]
            and booking["booking_status"] in (
                "Confirmed", "Active"
            )
        ):
            passes[pass_type.lower()] = {
                "download_url": url_for(
                    "download_booking_pass",
                    booking_id=booking_id,
                    pass_type=pass_type
                )
            }

    return jsonify({
        "success": True,
        "booking_id": booking_id,
        "passes": passes
    })


@app.route(
    "/api/qr/download/<int:booking_id>/<pass_type>",
    methods=["GET"]
)
def download_booking_pass(booking_id, pass_type):

    user = get_current_user()
    booking = models.get_booking(booking_id)

    if not user:
        return jsonify({
            "error": "Authentication required"
        }), 401

    if not booking:
        return jsonify({
            "error": "Booking not found"
        }), 404

    if booking["user_id"] != user["id"]:
        return jsonify({
            "error": "Access denied"
        }), 403

    pass_type = pass_type.upper()

    if pass_type not in ("ENTRY", "EXIT"):
        return jsonify({
            "error": "Invalid pass type"
        }), 400

    qr_pass = models.get_booking_pass(
        booking_id, pass_type
    )

    if not qr_pass:
        return jsonify({
            "error": "QR pass not issued"
        }), 404

    if (
        qr_pass["used_at"]
        or qr_pass["revoked_at"]
        or booking["booking_status"] not in (
            "Confirmed", "Active"
        )
    ):
        return jsonify({
            "error": "QR pass is no longer valid"
        }), 409

    qr_data = (
        f"SMART-PARK:TYPE={pass_type}:"
        f"ID={booking_id}:"
        f"TOKEN={qr_pass['qr_token']}"
    )

    image = qrcode.make(qr_data)

    buffer = BytesIO()
    image.save(buffer, format="PNG")
    buffer.seek(0)

    response = send_file(
        buffer,
        mimetype="image/png",
        as_attachment=True,
        download_name=(
            f"ParkSphere_{booking_id}_{pass_type}.png"
        ),
        max_age=0
    )

    response.headers["Cache-Control"] = "no-store"

    return response


@app.route("/api/dashboard-stats", methods=["GET"])
def api_dashboard_stats():
    return jsonify(models.get_dashboard_stats())


@app.route("/api/gate/entry/<int:booking_id>", methods=["POST"])
def api_gate_entry(booking_id):
    return jsonify({
        "success": False,
        "error": "Entry requires a valid ENTRY QR pass."
    }), 403


@app.route("/api/gate/exit/<int:booking_id>", methods=["POST"])
def api_gate_exit(booking_id):
    return jsonify({
        "success": False,
        "error": "Exit requires a valid EXIT QR pass."
    }), 403


@app.route("/api/gate/poll", methods=["GET"])
@app.route("/api/rpi/entry-gate-poll", methods=["GET"])
def api_gate_poll():
    """Endpoint polled continuously by Raspberry Pi to know when to raise Entry Barrier Servo (GPIO 18)."""
    global rpi_entry_gate_open
    if rpi_entry_gate_open:
        rpi_entry_gate_open = False
        return jsonify({"open": True, "duration": 5})
    return jsonify({"open": False})


@app.route("/api/gate/scan", methods=["POST"])
@app.route("/api/rpi/camera-scan", methods=["POST"])
def api_rpi_camera_scan():

    global rpi_entry_gate_open

    data = request.get_json(silent=True) or {}
    qr_data = data.get("qr_data", "")

    def reject(message):
        return jsonify({
            "success": False,
            "verified": False,
            "message": message
        }), 400

    if not isinstance(qr_data, str):
        return reject("Invalid QR data.")

    qr_data = qr_data.strip()

    # Validate QR format
    match = re.fullmatch(
        r"SMART-PARK:ID=(\d{1,12}):"
        r"VEHICLE=([^:]+):"
        r"SLOT=([^:]+):"
        r"TOKEN=([a-fA-F0-9]+)",
        qr_data
    )

    if not match:
        return reject("Invalid QR code.")

    booking_id = int(match.group(1))
    vehicle_number = match.group(2)
    slot_number = match.group(3)
    received_token = match.group(4)

    # Check booking
    booking = models.get_booking(booking_id)

    if not booking:
        return reject("Booking not found.")

    if booking.get("booking_status") not in (
        "Confirmed", "Reserved"
    ):
        return reject("Booking already used or inactive.")

    # Check stored QR token
    qr_info = models.get_qr(booking_id)

    if not qr_info:
        return reject("QR pass not found.")

    stored_token = str(qr_info.get("qr_token") or "")

    if not stored_token or not hmac.compare_digest(
        received_token, stored_token
    ):
        return reject("QR verification failed.")

    # Verify vehicle and slot details
    if vehicle_number != booking.get("vehicle_number"):
        return reject("Vehicle details do not match.")

    if slot_number != booking.get("slot_number"):
        return reject("Parking slot does not match.")

    # Check recorded demo payment
    payment = models.get_booking_payment(booking_id)

    if not payment or payment.get("payment_status") != "Success":
        return reject("Payment not completed.")

    # Update booking and parking status
    if not models.vehicle_entry(booking_id):
        return reject("Unable to process vehicle entry.")

    method = (
        "RPI_CAMERA"
        if request.path == "/api/rpi/camera-scan"
        else "WEB_SCANNER"
    )

    models.record_gate_event(
        "ENTRY",
        booking_id,
        vehicle_number,
        "OPEN",
        method
    )

    # Queue authorized entry requests
    rpi_entry_gate_open = True

    return jsonify({
        "success": True,
        "verified": True,
        "booking_id": booking_id,
        "vehicle_number": vehicle_number,
        "slot_number": slot_number,
        "message": (
            f"QR verified successfully! "
            f"Entry authorized for slot {slot_number}."
        )
    })


# ============================================================
# 4 ULTRASONIC SENSORS TELEMETRY API (Raspberry Pi -> Database)
# ============================================================
@app.route("/api/sensors/update", methods=["POST"])
def api_sensors_update():
    """
    Receives live ultrasonic sensor distance telemetry from Raspberry Pi.
    Saves raw readings into sensor_telemetry table and updates parking_slots in database.
    Payload: {"slots": {"A1": {"distance_cm": 8.2, "status": "Occupied"}, ...}}
             or {"slots": {"A1": "Occupied", "A2": "Available"}}
    """
    data = request.get_json() or {}
    slot_updates = data.get("slots", {})

    for slot_num, val in slot_updates.items():
        if isinstance(val, dict):
            status = val.get("status", "Available")
            dist = float(val.get("distance_cm", 99.0))
            models.record_sensor_reading(slot_num, dist, status)
        else:
            status = str(val)
            dist = 8.0 if status == "Occupied" else 45.0
            models.record_sensor_reading(slot_num, dist, status)

    return jsonify({"success": True, "updated_count": len(slot_updates)})

@app.route("/api/sensors/live", methods=["GET"])
def api_sensors_live():
    """Returns live ultrasonic sensor distances and occupancy status for real-time frontend dashboard."""
    slots = models.get_all_slots()
    return jsonify({"slots": slots})

# ============================================================
# VEHICLE EXIT & RASPBERRY PI EXIT GATE SERVO (GPIO 13) APIS
# ============================================================
@app.route("/api/gate/exit-poll", methods=["GET"])
@app.route("/api/rpi/exit-gate-poll", methods=["GET"])
def api_gate_exit_poll():
    """Polled continuously by Raspberry Pi to know when to raise Exit Barrier Servo (GPIO 13)."""
    global rpi_exit_gate_open
    if rpi_exit_gate_open:
        rpi_exit_gate_open = False
        return jsonify({"open": True, "duration": 5})
    return jsonify({"open": False})

@app.route("/api/gate/calculate-exit/<int:booking_id>", methods=["GET"])
def api_calculate_exit(booking_id):
    """Raspberry Pi / Backend calculates total parking elapsed time + fare."""
    hourly_rate = float(models.get_setting("hourly_rate", 30))
    fare_info = models.calculate_exit_fare(booking_id, hourly_rate=hourly_rate)
    if fare_info:
        return jsonify({"success": True, "fare_info": fare_info})
    return jsonify({"success": False, "error": "Booking not found"}), 404


@app.route("/api/gate/exit-pay-and-open", methods=["POST"])
@app.route("/api/gate/exit-payment", methods=["POST"])
def api_exit_pay_and_open():

    user = get_current_user()

    if not user:
        return jsonify({
            "success": False,
            "error": "Authentication required"
        }), 401

    data = request.get_json(silent=True) or {}

    try:
        booking_id = int(data.get("booking_id"))
    except (TypeError, ValueError):
        return jsonify({
            "success": False,
            "error": "Invalid booking ID"
        }), 400

    conn = database.get_connection()

    try:
        conn.execute("BEGIN IMMEDIATE")

        booking = conn.execute(
            """
            SELECT b.*, l.actual_entry_at,
                   l.parked_at, l.vacated_at,
                   l.exit_authorized_at,
                   l.actual_exit_at
            FROM bookings b
            JOIN booking_lifecycle l
                ON b.booking_id = l.booking_id
            WHERE b.booking_id = ?
            """,
            (booking_id,)
        ).fetchone()

        if not booking:
            return jsonify({
                "success": False,
                "error": "Booking not found"
            }), 404

        if booking["user_id"] != user["id"]:
            return jsonify({
                "success": False,
                "error": "Access denied"
            }), 403

        if booking["booking_status"] != "Active":
            return jsonify({
                "success": False,
                "error": "Booking is not active"
            }), 409

        if (
            not booking["actual_entry_at"]
            or not booking["parked_at"]
            or not booking["vacated_at"]
        ):
            return jsonify({
                "success": False,
                "error": "Vehicle must enter, park and vacate the slot"
            }), 409

        if (
            booking["exit_authorized_at"]
            or booking["actual_exit_at"]
        ):
            return jsonify({
                "success": False,
                "error": "Exit already processed"
            }), 409

        fare_info = models.calculate_exit_fare(
            booking_id
        )

        if not fare_info:
            return jsonify({
                "success": False,
                "error": "Unable to calculate fare"
            }), 409

        balance = fare_info["balance_due"]

        timestamp = datetime.now().strftime(
            "%Y-%m-%d %H:%M:%S"
        )

        payment_id = None

        if balance > 0:

            cursor = conn.execute(
                """
                INSERT INTO payments
                (
                    booking_id, amount,
                    payment_method, payment_status,
                    payment_time
                )
                VALUES (?, ?, 'DEMO', 'Success', ?)
                """,
                (booking_id, balance, timestamp)
            )

            payment_id = cursor.lastrowid

            conn.execute(
                """
                INSERT INTO parking_history
                (booking_id, action, action_time)
                VALUES (?, ?, ?)
                """,
                (
                    booking_id,
                    f"Demo exit payment of Rs.{balance}",
                    timestamp
                )
            )

        conn.commit()

    except Exception:
        conn.rollback()
        app.logger.exception("Exit payment failed")

        return jsonify({
            "success": False,
            "error": "Unable to process exit payment"
        }), 500

    finally:
        conn.close()

    exit_pass = models.generate_booking_pass(
        booking_id,
        "EXIT",
        QR_FOLDER
    )

    if not exit_pass:
        return jsonify({
            "success": False,
            "error": "Unable to generate EXIT QR"
        }), 500

    return jsonify({
        "success": True,
        "demo_payment": True,
        "booking_id": booking_id,
        "payment_id": payment_id,
        "amount_paid": balance,
        "exit_authorized": False,
        "exit_qr": url_for(
            "download_booking_pass",
            booking_id=booking_id,
            pass_type="EXIT"
        ),
        "fare_info": models.calculate_exit_fare(
            booking_id
        ),
        "message": (
            "Payment cleared. EXIT QR is ready."
        )
    })


@app.route("/api/rpi/exit-trigger", methods=["POST"])
def api_rpi_exit_trigger():

    return jsonify({
        "success": False,
        "error": "Exit requires a valid EXIT QR pass"
    }), 403

@app.route("/api/settings", methods=["POST"])
def api_save_settings():
    data = request.get_json() or {}
    user = get_current_user()

    # Update profile if provided
    if user and "username" in data:
        models.update_user(user["id"], data.get("username"), data.get("email"), data.get("phone"))

    # Update system parameters
    for key in ["total_slots", "hourly_rate", "opening_time", "closing_time",
                "email_notifications", "sms_notifications", "low_parking_alert",
                "payment_notifications", "theme", "language", "qr_validation", "auto_logout"]:
        if key in data:
            models.set_setting(key, str(data[key]))

    return jsonify({"success": True, "message": "Settings saved successfully."})

@app.route("/api/chat", methods=["POST"])
def api_chat():
    data = request.get_json() or {}
    user_msg = (data.get("message") or "").strip().lower()

    if not user_msg:
        return jsonify({"reply": "Please ask a question about parking, slots, tariffs, or passes!"})

    # Intelligent parking assistant response generator
    if any(w in user_msg for w in ["rate", "charge", "cost", "price", "fee", "tariff", "pricing"]):
        hourly = models.get_setting("hourly_rate", 30)
        reply = (f"The standard parking charge is ₹{hourly}/hour for 4-wheelers and EV vehicles. "
                 f"We also offer discounted daily parking passes and EV charging slots.")

    elif any(w in user_msg for w in ["available", "vacancy", "free slot", "empty", "space", "find slot"]):
        avail = models.get_available_slots()
        slot_names = ", ".join([s["slot_number"] for s in avail[:6]])
        count = len(avail)
        reply = (f"We currently have {count} available slots ready for booking, including slots: {slot_names}. "
                 f"You can reserve any available space instantly via the 'Book Slot' tab.")

    elif any(w in user_msg for w in ["qr", "pass", "barcode", "scan", "code", "ticket"]):
        reply = ("Once your slot reservation and payment are confirmed, a secure encrypted QR pass is automatically generated. "
                 "You can download or print it from the 'QR Code' tab. Present this code at the Raspberry Pi barrier scanner for touchless gate access.")

    elif any(w in user_msg for w in ["payment", "upi", "pay", "google pay", "phonepe", "paytm", "refund"]):
        reply = ("We support all standard UPI applications including PhonePe, Google Pay, Paytm, and BHIM UPI, as well as net banking and cards. "
                 "All transactions are instantly verified and tamper-proof.")

    elif any(w in user_msg for w in ["time", "hours", "timing", "open", "close"]):
        open_time = models.get_setting("opening_time", "08:00")
        close_time = models.get_setting("closing_time", "22:00")
        reply = f"Our parking facility operates daily from {open_time} to {close_time}. 24×7 automated QR exit is active for vehicles already parked."

    elif any(w in user_msg for w in ["gate", "barrier", "raspberry pi", "sensor", "hardware", "camera"]):
        reply = ("Our entry gate is equipped with a Raspberry Pi 3B / ESP32 controller, a high-speed QR camera, and a precision servo barrier. "
                 "You can test gate entry and exit simulations directly from your Dashboard!")

    elif any(w in user_msg for w in ["cancel", "refund", "change"]):
        reply = "Bookings can be managed or cancelled under the 'History' tab before vehicle check-in. Refunds are processed back to the original UPI payment method."

    elif any(w in user_msg for w in ["hello", "hi", "hey", "help"]):
        reply = ("Hello! I am your 24×7 Smart Parking Assistant. "
                 "I can help you check live slot availability, review parking tariffs, guide you through UPI payments, and generate your QR entry pass. What would you like to know?")

    else:
        reply = ("Thank you for reaching out! You can book slots directly in the 'Book Slot' menu, inspect live floor layouts in 'Parking Slots', "
                 "or review financial analytics in 'Reports'. Feel free to ask me about rates, QR passes, or available slots!")

    return jsonify({"reply": reply})


# ============================================================
# ParkSphere Local Network Server
# ============================================================

if __name__ == "__main__":

    # Keep access local until security changes are completed.
    host = "127.0.0.1"

    print("=" * 55)
    print("ParkSphere - Smart Parking Management System")
    print(f"Server Host : {host}")
    print(f"Server Port : {config.PORT}")
    print(f"Local URL   : http://localhost:{config.PORT}")
    print("=" * 55)

    serve(
        app,
        host=host,
        port=config.PORT,
        threads=4
    )

