# ============================================================
# Smart Parking Management System - Web Server & REST API
# Built with Flask, SQLite, and Real-time Telemetry
# ============================================================

import os
import posixpath
import re
import hmac
import math
import secrets
import threading
import time
from collections import deque
from datetime import datetime, timedelta
from flask import abort, g, Flask, render_template, request, jsonify, session, redirect, url_for, send_file
from io import BytesIO
import qrcode

import database
import models
import seed_data
import config

from waitress import serve

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY") or os.urandom(32)
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax", MAX_CONTENT_LENGTH=65536)

QR_FOLDER = str(config.QR_FOLDER)
os.makedirs(QR_FOLDER, exist_ok=True)

# Initialize database schema and default seeds on boot
with app.app_context():
    seed_data.init_db()


def get_current_user():
    user = models.get_user(session['user_id']) if session.get('user_id') else None
    if user and session.get('session_version') == user.get('session_version',1):
        return user
    return None



@app.before_request
def protect_routes():
    if request.endpoint is None: return None
    if request.endpoint == "static" and posixpath.normpath(str((request.view_args or {}).get("filename", ""))).startswith("qr_codes/"):
        abort(404)
    hardware = {"/api/sensors/update", "/api/gate/poll", "/api/rpi/entry-gate-poll", "/api/gate/exit-poll", "/api/rpi/exit-gate-poll", "/api/rpi/camera-scan", "/api/rpi/exit-trigger", "/api/rpi/gate-result"}
    if request.path in hardware:
        key = config.HARDWARE_API_KEY
        if key and request.remote_addr == '127.0.0.1' and hmac.compare_digest(key.encode(),request.headers.get('X-Hardware-Key','').encode()): return None
        return fail('Hardware authentication failed',403)
    if request.method == 'POST':
        if not request.is_json: return fail('JSON required',415)
        origin = request.headers.get('Origin')
        if origin and origin.rstrip('/') != request.host_url.rstrip('/'): return fail('Origin denied',403)
    if request.endpoint in {'index','login','register','api_register','api_login','static','forgot_password','api_reset_request','api_reset_password','healthz'}: return None
    user = get_current_user()
    if not user:
        return fail('Authentication required',401) if request.path.startswith('/api/') else redirect(url_for('login'))
    if request.endpoint in {'reports','scan','admin_requests','api_review','api_admin_settings','api_operational','api_sensors_live','api_scanner_status'} or request.path == '/api/gate/scan':
        if not is_admin(user): abort(403)
    return None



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
    return dashboard_page('home.html')

@app.route("/dashboard")
def dashboard():
    return dashboard_page('dashboard.html')

@app.route("/slotbooking")
@app.route("/booking")
def slotbooking():
    user = get_current_user()
    available_slots = models.get_available_slots()
    all_slots = models.get_all_slots()
    hourly_rate = float(models.get_setting("hourly_rate", 30))
    return render_template("slotbooking.html", user=user, available_slots=available_slots, all_slots=all_slots, hourly_rate=hourly_rate)

@app.route("/parking")
def parking():
    user = get_current_user()
    slots = models.get_all_slots()
    return render_template("parking.html", user=user, slots=slots)

@app.route("/payment")
def payment():
    user=get_current_user()
    booking=selected_booking(user)
    paid = models.get_total_paid(booking['booking_id']) if booking else 0
    summary = {'total_paid': paid, 'balance_due': round(max(0, float(booking['amount']) - paid), 2)} if booking else {}
    return render_template('payment.html',user=user,booking=booking,bookings=models.get_user_bookings(user['id']),already_paid=paid,payment_summary=summary)

@app.route("/qr")
def qr():
    user=get_current_user()
    booking=selected_booking(user)
    return render_template('qr.html',user=user,booking=booking,bookings=models.get_user_bookings(user['id']),qr_info=None,total_paid=models.get_total_paid(booking['booking_id']) if booking else 0)

@app.route("/history")
def history():
    user = get_current_user()
    logs = models.get_history(50, user_id=None if is_admin(user) else user["id"])
    return render_template("history.html", user=user, history_logs=logs, my_bookings=[] if is_admin(user) else models.get_user_bookings(user["id"]))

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
rpi_exit_gate_open = False      # Legacy polling disabled for GPIO controller

@app.route("/scan")
def scan():
    user = get_current_user()
    return render_template("scan.html", user=user)

@app.route("/exit")
def exit_kiosk():
    user = get_current_user()
    active_bookings = models.execute_query(
        "SELECT b.*, s.slot_number FROM bookings b JOIN parking_slots s ON b.slot_id = s.slot_id WHERE b.booking_status = 'Active' AND b.user_id = ? ORDER BY b.booking_id DESC",
        (user["id"],), fetch_all=True
    )
    return render_template("exit.html", user=user, active_bookings=active_bookings)

# ============================================================
# RESTFUL JSON APIS
# ============================================================

@app.route("/api/login", methods=["POST"])
def api_login():
    data = payload()
    email,password = data.get('email'),data.get('password')
    if not isinstance(email,str) or not isinstance(password,str) or len(password)>128: return fail('Invalid credentials',401)
    user = models.login_user(email,password)
    role = data.get('role') or data.get('login_type') or data.get('login_role')
    if not user or (role and str(role).lower()!=str(user['role']).lower()): return fail('Invalid credentials',401)
    session.clear()
    session.update(user_id=user['id'],session_version=user.get('session_version',1))
    return jsonify(success=True,user=user,redirect_url='/dashboard')

@app.route("/api/logout", methods=["POST"])
def api_logout():
    session.clear()
    return jsonify({"success": True})

def live_snapshot():
    """Server-timed freshness, independent of the Mac's clock/time zone."""
    slots = models.get_all_slots()
    now = datetime.now()
    for slot in slots:
        try:
            stamp = datetime.fromisoformat(slot["last_sensor_update"])
            age = (now - stamp).total_seconds()
            slot["last_sensor_update"] = stamp.astimezone().isoformat()
            slot["sensor_fresh"] = (
                0 <= age <= config.HARDWARE_OFFLINE_TIMEOUT
                and slot["status"] != "Unknown"
                and slot["distance_cm"] is not None
            )
        except (ValueError, TypeError, KeyError):
            slot["sensor_fresh"] = False
        if not slot["sensor_fresh"]:
            slot["distance_cm"] = None
            slot["status"] = "Unknown"
    with scanner_lock:
        heartbeat = scanner_status["heartbeat"]
        online = heartbeat is not None and time.monotonic() - heartbeat < config.HARDWARE_OFFLINE_TIMEOUT
        camera_online = online and scanner_status["camera_online"]
    return {
        "slots": slots,
        "mode": "SIMULATION" if config.SIMULATION_MODE else "HARDWARE",
        "controller_online": online,
        "camera_online": camera_online,
        "camera_configured": config.CAMERA_TYPE == "IP_WEBCAM" and bool(config.CAMERA_SOURCE),
        "fresh_sensors": sum(s["sensor_fresh"] for s in slots),
        "server_time": now.astimezone().isoformat()
    }


@app.route("/api/slots", methods=["GET"])
def api_slots():
    result = live_snapshot()
    response = jsonify(result)
    response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/healthz")
def healthz():
    # The installer's local-only readiness probe never exposes private records.
    if request.remote_addr != "127.0.0.1":
        abort(403)
    result = live_snapshot()
    result.pop("slots")
    result["success"] = True
    response = jsonify(result)
    response.headers["Cache-Control"] = "no-store"
    return response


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

    if data.get("booking_type") == "PREBOOKING" and booking_type != "PREBOOKING":
        return fail("Choose a future entry time for prebooking")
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

    if user.get("wallet_balance") is None or user["wallet_balance"] < amount:
        return fail("Insufficient demo wallet balance",409)
    try:
        booking_id = models.create_booking(
            user_id=user["id"],
            slot_id=slot_id,
            vehicle_number=vehicle_number,
            entry_time=entry_time,
            exit_time=exit_time,
            amount=amount,
            booking_type=booking_type,
            vehicle_type=str(data.get("vehicle_type", "Standard"))
        )

    except ValueError as e:
        return jsonify({
            "success": False,
            "error": str(e)
        }), 409

    return jsonify({
        "success": True,
        "booking_id": booking_id,
        "paid": True,
        "booking_type": booking_type,
        "amount": amount,
        "entry_time": entry_time,
        "exit_time": exit_time
    })


@app.post('/api/bookings/<int:booking_id>/cancel')
def api_cancel_booking(booking_id):
    user=get_current_user()
    if is_admin(user): return fail('User accounts only',403)
    try: return jsonify(success=True,refund=models.cancel_booking(booking_id,user['id']))
    except ValueError as exc: return fail(str(exc),409)

@app.post('/api/admin/clear-test-data')
def api_clear_test_data():
    user=get_current_user()
    if not is_admin(user): return fail('Administrator required',403)
    if payload().get('confirmation')!='CLEAR TEST DATA': return fail('Confirmation required')
    try: return jsonify(success=True,backup=models.clear_test_data(user['id']))
    except ValueError as exc: return fail(str(exc),409)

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

    conn = database.get_connection()
    try:
        conn.execute('BEGIN IMMEDIATE')
        current=conn.execute('SELECT * FROM bookings WHERE booking_id=?',(booking_id,)).fetchone()
        if not current or current['booking_status']!='Confirmed' or current['user_id']!=user['id']: return fail('Booking unavailable',409)
        paid=conn.execute("SELECT COALESCE(SUM(amount),0) FROM payments WHERE booking_id=? AND payment_status='Success'",(booking_id,)).fetchone()[0]
        balance=round(max(0,float(current['amount'])-float(paid)),2)
        payment_id=models.debit_wallet(conn,user['id'],booking_id,balance)
        models.issue_pass_in_transaction(conn,booking_id,'ENTRY')
        exit_pass = booking_type == 'PREBOOKING'
        if exit_pass: models.issue_pass_in_transaction(conn,booking_id,'EXIT')
        conn.commit()
    except models.InsufficientWallet as exc:
        return fail(str(exc),409)
    except Exception:
        app.logger.exception("Initial wallet payment failed")
        return fail("Unable to process wallet payment",500)
    finally:
        conn.close()

    return jsonify({
        "success": True,
        "demo_payment": True,
        "payment_id": payment_id,
        "booking_id": booking_id,
        "booking_type": booking_type,
        "amount_paid": balance,
        "entry_qr": url_for("download_booking_pass", booking_id=booking_id, pass_type="ENTRY"),
        "exit_qr": (
            url_for("download_booking_pass", booking_id=booking_id, pass_type="EXIT")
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
    user=get_current_user()
    if is_admin(user):
        result = models.get_dashboard_stats()
        result["pending_requests"] = database.execute_query("SELECT COUNT(*) AS c FROM site_requests WHERE status='PENDING'",fetch_one=True)["c"]
        result["approved_locations"] = database.execute_query("SELECT COUNT(*) AS c FROM site_requests WHERE status='APPROVED'",fetch_one=True)["c"]
    else:
        result = models.get_user_stats(user["id"])
        result["wallet_balance"] = user.get("wallet_balance")
    response = jsonify(result)
    response.headers["Cache-Control"] = "no-store"
    return response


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

    if not config.SIMULATION_MODE and request.path != "/api/rpi/camera-scan":
        return fail("Use the dedicated authenticated QR scanner",403)
    data = request.get_json(silent=True)

    def reject(message, status=400):
        remember_scan({"verified":False,"message":message})
        return jsonify({
            "success": False,
            "verified": False,
            "message": message
        }), status

    if not isinstance(data, dict):
        return reject("Invalid request")

    qr_data = data.get("qr_data", "")

    if not isinstance(qr_data, str):
        return reject("Invalid QR data")

    qr_data = qr_data.strip()

    # Identify ENTRY or EXIT QR
    match = re.fullmatch(
        r"SMART-PARK:TYPE=(ENTRY|EXIT):"
        r"ID=(\d{1,12}):"
        r"TOKEN=([a-f0-9]{64})",
        qr_data
    )

    if not match:
        return reject("Invalid ParkSphere QR code")

    pass_type = match.group(1)
    booking_id = int(match.group(2))
    received_token = match.group(3)

    cycle_id = None if config.SIMULATION_MODE else secrets.token_hex(24)
    try:

        booking = models.get_booking(booking_id)

        if not booking:
            return reject("Booking not found", 404)

        # ENTRY QR verification
        if pass_type == "ENTRY":

            verified, message = models.verify_entry_pass(
                booking_id,
                received_token, cycle_id
            )

        # EXIT QR verification
        else:

            verified, message = models.verify_exit_pass(
                booking_id,
                received_token, cycle_id
            )

        if not verified:
            return reject(message, 409)

        method = (
            "RPI_CAMERA"
            if request.path == "/api/rpi/camera-scan"
            else "WEB_SCANNER"
        )

        app.logger.info(
            "%s QR verified for booking %s via %s",
            pass_type,
            booking_id,
            method
        )

        result = {
            "success": True,
            "verified": True,
            "test_mode": config.SIMULATION_MODE,
            "cycle_id": cycle_id,
            "pass_type": pass_type,
            "booking_id": booking_id,
            "vehicle_number": booking["vehicle_number"],
            "slot_number": booking["slot_number"],
            "authorization_duration": (
                config.EXIT_AUTHORIZATION_SECONDS if pass_type == "EXIT" else config.ENTRY_AUTHORIZATION_SECONDS
            ),
            "message": message
        }
        remember_scan(result)
        return jsonify(result)

    except Exception:

        app.logger.exception("QR verification failed")

        return reject(
            "Unable to verify QR pass",
            500
        )


# ============================================================
# 4 ULTRASONIC SENSORS TELEMETRY API (Raspberry Pi -> Database)
# ============================================================
@app.route("/api/sensors/update", methods=["POST"])
def api_sensors_update():
    data=payload()
    if data.get('source') != config.SENSOR_SOURCE:
        return fail('Incorrect sensor source for current mode',409)
    slots=data.get('slots')
    if not isinstance(slots,dict) or not slots: return fail('Invalid slots')
    readings=[]
    for name,val in slots.items():
        if name not in config.MONITORED_SLOTS or not isinstance(val,dict): return fail('Invalid sensor')
        if val.get('status')=='Unknown' and val.get('distance_cm') is None:
            readings.append((name,None,'Unknown'))
            continue
        try:
            if isinstance(val['distance_cm'],bool): raise ValueError()
            dist=float(val['distance_cm'])
        except (KeyError,ValueError,TypeError): return fail('Invalid distance')
        if not config.SENSOR_MIN_DISTANCE_CM<=dist<=config.SENSOR_MAX_DISTANCE_CM: return fail('Invalid distance')
        status='Occupied' if dist<=config.SENSOR_THRESHOLD_CM else 'Available'
        if val.get('status')!=status: return fail('Inconsistent reading')
        readings.append((name,dist,status))
    with database.transaction() as conn:
        count=sum(bool(models.record_sensor_reading(*r,conn=conn)) for r in readings)
    if count==len(readings):
        with scanner_lock:
            scanner_status["heartbeat"]=time.monotonic()
            scanner_status["camera_online"]=data.get("camera_online") is True
    return jsonify(success=count==len(readings),updated_count=count)


@app.post("/api/rpi/gate-result")
def api_gate_result():
    if config.SIMULATION_MODE: return fail("Physical gate results not accepted in simulation",409)
    data=payload()
    cycle_id=data.get("cycle_id")
    completed=data.get("completed")
    if not isinstance(cycle_id,str) or not re.fullmatch(r"[a-f0-9]{48}",cycle_id) or type(completed) is not bool:
        return fail("Invalid gate result")
    try:
        models.finish_gate_cycle(cycle_id,completed)
        return jsonify(success=True)
    except ValueError as exc:
        return fail(str(exc),409)


scanner_lock=threading.Lock()
scanner_status={"heartbeat":None,"camera_online":False,"day":None,"verified":0,"rejected":0}
recent_scans=deque(maxlen=20)


def remember_scan(result):
    now=datetime.now()
    with scanner_lock:
        today=now.date()
        if scanner_status["day"]!=today:
            scanner_status.update(day=today,verified=0,rejected=0)
        scanner_status["verified" if result.get("verified") else "rejected"]+=1
        # Never retain QR tokens, private key, or cycle identifier in UI data.
        record={k:result[k] for k in ("verified","message","pass_type","booking_id","vehicle_number","slot_number","authorization_duration") if k in result}
        record["scanned_at"]=now.strftime("%Y-%m-%d %H:%M:%S")
        recent_scans.appendleft(record)


@app.get("/api/admin/scanner-status")
def api_scanner_status():
    with scanner_lock:
        heartbeat=scanner_status["heartbeat"]
        online=heartbeat is not None and time.monotonic()-heartbeat<config.HARDWARE_OFFLINE_TIMEOUT
        today=scanner_status["day"]==datetime.now().date()
        scans=list(recent_scans)
        return jsonify(success=True,controller_online=online,
                       camera_online=online and scanner_status["camera_online"],
                       verified_today=scanner_status["verified"] if today else 0,
                       rejected_today=scanner_status["rejected"] if today else 0,
                       latest_scan=scans[0] if scans else None,recent_scans=scans)

@app.route("/api/sensors/live", methods=["GET"])
def api_sensors_live():
    """Returns live ultrasonic sensor distances and occupancy status for real-time frontend dashboard."""
    return api_slots()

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
    owned_booking(booking_id)
    fare=models.calculate_exit_fare(booking_id)
    return jsonify(success=True,fare_info=fare) if fare else fail('Fare unavailable',409)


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

        payment_id = models.debit_wallet(conn,user['id'],booking_id,balance)
        models.issue_pass_in_transaction(conn,booking_id,'EXIT')

        conn.commit()

    except models.InsufficientWallet as exc:
        conn.rollback()
        return fail(str(exc),409)
    except Exception:
        conn.rollback()
        app.logger.exception("Exit payment failed")

        return jsonify({
            "success": False,
            "error": "Unable to process exit payment"
        }), 500

    finally:
        conn.close()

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
    return fail('Use profile or administrator settings endpoints',403)

@app.route("/api/chat", methods=["POST"])
def api_chat():
    user=get_current_user(); msg=str(payload().get('message',''))[:1000].lower()
    if is_admin(user) and any(w in msg for w in ('revenue','earning','report')):
        stats=models.get_dashboard_stats(); reply=f"Recorded demo revenue: ₹{stats['total_revenue']:.2f}."
    elif 'request' in msg or 'lease' in msg:
        rows=models.get_site_requests(None if is_admin(user) else user['id']); reply=f"Applications: {len(rows)}; pending: {sum(r['status']=='PENDING' for r in rows)}."
    elif 'booking' in msg or 'history' in msg:
        reply=f"Your active reservations: {models.get_user_stats(user['id'])['active_bookings']}. See History for details."
    elif 'payment' in msg: reply='Payments are simulated. No real money is collected.'
    elif 'qr' in msg: reply='Download your ENTRY pass after demo payment. EXIT requires parking, vacancy and cleared fare.'
    elif 'rate' in msg or 'cost' in msg: reply=f"Current hourly rate: ₹{models.get_setting('hourly_rate',30)}."
    else: reply=f"Available slots: {len(models.get_available_slots())}. Use Book Slot, My Bookings or Find Parking."
    return jsonify(reply=reply)


# ============================================================
# ParkSphere Local Network Server
# ============================================================


def fail(message,status=400):
    return jsonify(success=False,error=message,message=message),status

def payload():
    data=request.get_json(silent=True)
    if not isinstance(data,dict): abort(400)
    return data

def is_admin(user):
    return bool(user and str(user.get('role','')).lower()=='admin')

def owned_booking(bid):
    b=models.get_booking(bid)
    if not b or b['user_id']!=get_current_user()['id']: abort(404)
    return b

def selected_booking(user):
    bid=request.args.get('booking_id',type=int)
    if bid: return owned_booking(bid)
    rows=models.get_user_bookings(user['id'])
    return models.get_booking(rows[0]['booking_id']) if rows else None

def dashboard_page(template):
    user=get_current_user(); admin=is_admin(user)
    stats=models.get_dashboard_stats() if admin else {"available_slots": len(models.get_available_slots())}
    return render_template(template,user=user,stats=stats,user_stats=models.get_user_stats(user['id']),recent_bookings=models.get_recent_bookings(8) if admin else [],my_bookings=models.get_user_bookings(user['id']),slots=models.get_all_slots())

@app.route('/register')
def register(): return render_template('register.html')

@app.post('/api/register')
def api_register():
    d=payload()
    try:
        name,email,phone,password=(d.get(k,'') for k in ('username','email','phone','password'))
        if not all(isinstance(v,str) for v in (name,email,phone,password)) or not 2<=len(name.strip())<=100 or len(email)>100 or not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',email) or not re.fullmatch(r"\+?[0-9]{10,14}",phone.strip()): return fail('Invalid account details')
        user=models.create_user(name,email,phone,password)
        return jsonify(success=True) if user else fail('Email already registered',409)
    except ValueError as e: return fail(str(e))

@app.route('/list-space')
def list_space(): return render_template('list_space.html',user=get_current_user())

@app.route('/my-requests')
def my_requests():
    u=get_current_user(); return render_template('my_requests.html',user=u,site_requests=models.get_site_requests(u['id']))

@app.route('/admin/requests')
def admin_requests(): return render_template('admin_requests.html',user=get_current_user(),site_requests=models.get_site_requests())

@app.post('/api/site-requests')
def api_site_requests():
    try: return jsonify(success=True,request_id=models.create_site_request(get_current_user()['id'],payload()))
    except (ValueError,TypeError,KeyError) as e: return fail('Invalid property details')

@app.post('/api/admin/site-requests/<int:rid>/review')
def api_review(rid):
    d=payload()
    try:
        status=d.get('status'); ok=models.review_site_request(rid,get_current_user()['id'],status,d.get('admin_remarks',''))
        return jsonify(success=True,status=status) if ok else fail('Request already reviewed or missing',409)
    except ValueError as e: return fail(str(e))

@app.route('/find-parking')
def find_parking():
    station=database.execute_query('SELECT * FROM prototype_station WHERE station_id=1',fetch_one=True) or {}
    slots=models.get_all_slots(); station.update(hourly_rate=float(models.get_setting('hourly_rate',30)),total_slots=len(slots),available_slots=sum(s['status']=='Available' for s in slots))
    return render_template('find_parking.html',user=get_current_user(),prototype_station=station,approved_stations=models.get_approved_stations())

@app.post('/api/profile')
def api_profile():
    d=payload(); u=get_current_user()
    if not models.login_user(u['email'],d.get('current_password','')): return fail('Incorrect password',403)
    try:
        name,email,phone=(d.get(k,'') for k in ('username','email','phone'))
        if not all(isinstance(v,str) for v in (name,email,phone)) or not 2<=len(name.strip())<=100 or len(email)>100 or not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',email) or not re.fullmatch(r"\+?[0-9]{10,14}",phone.strip()): return fail('Invalid profile')
        return jsonify(success=True,user=models.update_user(u['id'],name,email,phone))
    except ValueError as e: return fail(str(e))

@app.post('/api/change-password')
def api_change_password():
    d=payload()
    if not models.change_password(get_current_user()['id'],d.get('current_password'),d.get('new_password')): return fail('Password change rejected')
    session.clear(); return jsonify(success=True)

@app.post('/api/admin/settings')
def api_admin_settings():
    d=payload()
    try:
        rate=float(d['hourly_rate']); opening=d['opening_time']; closing=d['closing_time']
        if not math.isfinite(rate) or not 0<=rate<=100000: raise ValueError()
        for v in (opening,closing): datetime.strptime(v,'%H:%M')
    except (KeyError,ValueError,TypeError): return fail('Invalid settings')
    for k,v in [('hourly_rate',rate),('opening_time',opening),('closing_time',closing)]: models.set_setting(k,v)
    return jsonify(success=True)

@app.errorhandler(403)
@app.errorhandler(404)
@app.errorhandler(400)
def request_error(error):
    return fail(error.name,error.code) if request.path.startswith('/api/') else (error.name,error.code)

@app.after_request
def private_response(response):
    if request.endpoint!='static': response.headers['Cache-Control']='no-store'
    response.headers['X-Content-Type-Options']='nosniff'
    return response



@app.get('/forgot-password')
def forgot_password():
    return render_template('forgot_password.html')

@app.post('/api/reset-request')
def api_reset_request():
    import time, smtplib, ssl
    from email.message import EmailMessage
    d=payload(); email=str(d.get('email','')).strip().lower()[:100]
    host=os.getenv('SMTP_HOST'); sender=os.getenv('SMTP_FROM')
    if not host or not sender: return fail('Email recovery is not configured. Contact the administrator.',503)
    now=int(time.time()); code=f'{secrets.randbelow(1000000):06d}'
    digest=hmac.new(app.secret_key if isinstance(app.secret_key,bytes) else app.secret_key.encode(),(email+':'+code).encode(),'sha256').hexdigest()
    with database.transaction() as conn:
        row=conn.execute('SELECT id FROM users WHERE lower(email)=? AND role=\'User\'',(email,)).fetchone()
        old=conn.execute('SELECT created_at FROM password_resets WHERE email=?',(email,)).fetchone()
        if old and now-old[0]<120: return jsonify(success=True,message='If eligible, a code will be sent.')
        if row: conn.execute('INSERT INTO password_resets(email,user_id,digest,created_at,attempts) VALUES(?,?,?,?,0) ON CONFLICT(email) DO UPDATE SET digest=excluded.digest,created_at=excluded.created_at,attempts=0,user_id=excluded.user_id',(email,row[0],digest,now))
    if row:
        try:
            msg=EmailMessage(); msg['From']=sender; msg['To']=email; msg['Subject']='ParkSphere password reset'; msg.set_content('Your reset code is '+code+'. It expires in 10 minutes.')
            with smtplib.SMTP(host,int(os.getenv('SMTP_PORT','587')),timeout=10) as smtp:
                smtp.starttls(context=ssl.create_default_context())
                if os.getenv('SMTP_USER'): smtp.login(os.environ['SMTP_USER'],os.environ['SMTP_PASSWORD'])
                smtp.send_message(msg)
        except Exception:
            app.logger.warning('Password reset email delivery failed')
    return jsonify(success=True,message='If eligible, a code will be sent.')

@app.post('/api/reset-password')
def api_reset_password():
    import time
    from werkzeug.security import generate_password_hash
    d=payload(); email=str(d.get('email','')).strip().lower()[:100]; code=str(d.get('code','')); password=d.get('password')
    if not isinstance(password,str) or not 12<=len(password)<=128 or not re.fullmatch(r'[0-9]{6}',code): return fail('Invalid code or password format')
    digest=hmac.new(app.secret_key if isinstance(app.secret_key,bytes) else app.secret_key.encode(),(email+':'+code).encode(),'sha256').hexdigest()
    with database.transaction() as conn:
        row=conn.execute('SELECT * FROM password_resets WHERE email=?',(email,)).fetchone()
        if not row or int(time.time())-row['created_at']>600 or row['attempts']>=5: return fail('Invalid or expired code')
        conn.execute('UPDATE password_resets SET attempts=attempts+1 WHERE email=?',(email,))
        if not hmac.compare_digest(digest,row['digest']): return fail('Invalid or expired code')
        changed=conn.execute("UPDATE users SET password=? WHERE id=? AND lower(email)=? AND role='User'",(generate_password_hash(password),row['user_id'],email)).rowcount
        conn.execute('DELETE FROM password_resets WHERE email=?',(email,))
        if not changed: return fail('Invalid or expired code')
        conn.execute('UPDATE account_security SET session_version=session_version+1,password_changed_at=CURRENT_TIMESTAMP WHERE user_id=?',(row['user_id'],))
    session.clear()
    return jsonify(success=True,message='Password updated. Sign in again.')

if __name__ == "__main__":

    # The launcher explicitly selects localhost or a trusted LAN.
    host = config.HOST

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

