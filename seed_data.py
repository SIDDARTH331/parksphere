
# ============================================================
# PARKSPHERE - DATABASE INITIALIZATION AND PRIVATE ADMIN SETUP
# SQLite | Raspberry Pi 3B | Offline Compatible
# ============================================================

import os
import re
import secrets
import sqlite3
import argparse

from pathlib import Path
from getpass import getpass
from datetime import datetime

from werkzeug.security import generate_password_hash
from database import DB_PATH, get_connection


BASE_DIR = Path(__file__).resolve().parent
SCHEMA_PATH = BASE_DIR / "schema.sql"

MONITORED_SLOTS = ("A1", "A2", "A3", "A4")


# ============================================================
# DATABASE MIGRATION
# ============================================================

def ensure_column(conn, table, column, definition):

    columns = {
        row["name"]
        for row in conn.execute(
            f"PRAGMA table_info({table})"
        ).fetchall()
    }

    if column not in columns:

        conn.execute(
            f"ALTER TABLE {table} "
            f"ADD COLUMN {column} {definition}"
        )

        print(f"[DB] Added {table}.{column}")


def migrate_database(conn):

    ensure_column(
        conn,
        "parking_slots",
        "distance_cm",
        "REAL DEFAULT NULL"
    )

    ensure_column(
        conn,
        "parking_slots",
        "last_sensor_update",
        "DATETIME"
    )


# ============================================================
# ACCOUNT SECURITY MIGRATION
# ============================================================

def migrate_accounts(conn):

    users = conn.execute(
        "SELECT id, email, password, role FROM users"
    ).fetchall()

    for user in users:

        user_id = user["id"]

        password = user["password"] or ""

        role = str(
            user["role"] or "User"
        ).strip().lower()

        email = str(
            user["email"] or ""
        ).strip().lower()

        conn.execute(
            """
            INSERT OR IGNORE INTO account_security
            (user_id)
            VALUES (?)
            """,
            (user_id,)
        )

        # Disable the previously hardcoded admin account.
        # Preserve its records and booking history.

        if email == "admin@gmail.com":

            conn.execute(
                """
                UPDATE account_security
                SET is_active = 0
                WHERE user_id = ?
                """,
                (user_id,)
            )

            if password == "admin123":

                conn.execute(
                    """
                    UPDATE users
                    SET password = ?
                    WHERE id = ?
                    """,
                    (
                        generate_password_hash(
                            secrets.token_urlsafe(48)
                        ),
                        user_id
                    )
                )

            continue

        # Convert legacy plaintext passwords.

        if not password.startswith(
            ("scrypt:", "pbkdf2:")
        ):

            conn.execute(
                """
                UPDATE users
                SET password = ?
                WHERE id = ?
                """,
                (
                    generate_password_hash(
                        password or secrets.token_urlsafe(48)
                    ),
                    user_id
                )
            )

            conn.execute(
                """
                UPDATE account_security
                SET session_version = session_version + 1,
                    password_changed_at = CURRENT_TIMESTAMP
                WHERE user_id = ?
                """,
                (user_id,)
            )

        # Do not automatically grant administrator access
        # to accounts with unrecognized legacy roles.

        if role not in ("user", "admin"):

            conn.execute(
                """
                UPDATE account_security
                SET is_active = 0
                WHERE user_id = ?
                """,
                (user_id,)
            )


# ============================================================
# PARKING SLOT INITIALIZATION
# ============================================================

def seed_parking_slots(conn):

    count = conn.execute(
        "SELECT COUNT(*) AS total FROM parking_slots"
    ).fetchone()["total"]

    if count == 0:

        print("[DB] Creating prototype parking slots...")

        for slot_number in MONITORED_SLOTS:

            conn.execute(
                """
                INSERT INTO parking_slots
                (
                    slot_number,
                    slot_type,
                    status,
                    distance_cm
                )
                VALUES (?, ?, ?, NULL)
                """,
                (
                    slot_number,
                    "Standard",
                    "Unknown"
                )
            )

    # Initialize physical sensor state separately.

    for slot_number in MONITORED_SLOTS:

        slot = conn.execute(
            """
            SELECT slot_id
            FROM parking_slots
            WHERE slot_number = ?
            """,
            (slot_number,)
        ).fetchone()

        if slot:

            conn.execute(
                """
                INSERT OR IGNORE INTO slot_sensor_state
                (
                    slot_id,
                    physical_status,
                    source
                )
                VALUES (?, 'Unknown', 'SIMULATION')
                """,
                (slot["slot_id"],)
            )

    total_slots = conn.execute(
        "SELECT COUNT(*) AS total FROM parking_slots"
    ).fetchone()["total"]

    conn.execute(
        """
        INSERT INTO system_settings
        (setting_key, setting_value)
        VALUES ('total_slots', ?)

        ON CONFLICT(setting_key)
        DO UPDATE SET
            setting_value = excluded.setting_value
        """,
        (str(total_slots),)
    )

    print(f"[DB] Total stored parking slots: {total_slots}")


# ============================================================
# DEFAULT SETTINGS
# Existing settings are preserved.
# ============================================================

def seed_settings(conn):

    defaults = {

        "hourly_rate": "30",

        "opening_time": "00:00",

        "closing_time": "23:59",

        "sensor_threshold_cm": "5",

        "sensor_interval_seconds": "2",

        "hardware_offline_timeout": "10",

        "entry_authorization_seconds": "5",

        "exit_authorization_seconds": "60",

        "platform_fee_percent": "0",

        "site_sharing_enabled": "true",

        "payment_mode": "DEMO",

        "timezone": "Asia/Kolkata",

        "theme": "Light Theme",

        "language": "English"

    }

    conn.executemany(
        """
        INSERT OR IGNORE INTO system_settings
        (setting_key, setting_value)
        VALUES (?, ?)
        """,
        list(defaults.items())
    )


# ============================================================
# PROTOTYPE STATION
# ============================================================

def seed_prototype_station(conn):

    conn.execute(
        """
        INSERT OR IGNORE INTO prototype_station
        (
            station_id,
            name
        )
        VALUES (
            1,
            'ParkSphere Smart Parking Station'
        )
        """
    )


# ============================================================
# PRIVATE ADMINISTRATOR CREATION
# Administrator credentials are never hardcoded.
# ============================================================

def create_private_admin():

    init_db()

    print("\n" + "=" * 55)
    print("PARKSPHERE - PRIVATE ADMINISTRATOR SETUP")
    print("=" * 55)

    username = input(
        "Administrator name: "
    ).strip()

    email = input(
        "Private administrator email: "
    ).strip().lower()

    if not username or len(username) > 100:

        raise ValueError(
            "Invalid administrator name."
        )

    if (
        len(email) > 100
        or not re.fullmatch(
            r"[^@\s]+@[^@\s]+\.[^@\s]+",
            email
        )
    ):

        raise ValueError(
            "Invalid administrator email."
        )

    if email == "admin@gmail.com":

        raise ValueError(
            "The old default administrator email "
            "cannot be reused."
        )

    password = getpass(
        "Administrator password: "
    )

    confirm_password = getpass(
        "Confirm administrator password: "
    )

    if not 12 <= len(password) <= 128:

        raise ValueError(
            "Password must contain 12–128 characters."
        )

    if password != confirm_password:

        raise ValueError(
            "Passwords do not match."
        )

    conn = get_connection()

    try:

        conn.execute("BEGIN IMMEDIATE")

        existing = conn.execute(
            """
            SELECT id
            FROM users
            WHERE lower(email) = ?
            """,
            (email,)
        ).fetchone()

        if existing:

            raise ValueError(
                "Email already registered. "
                "Existing accounts cannot be "
                "automatically promoted."
            )

        cursor = conn.execute(
            """
            INSERT INTO users
            (
                username,
                email,
                phone,
                password,
                role
            )
            VALUES (?, ?, NULL, ?, 'Admin')
            """,
            (
                username,
                email,
                generate_password_hash(password)
            )
        )

        admin_id = cursor.lastrowid

        conn.execute(
            """
            INSERT INTO account_security
            (
                user_id,
                is_active,
                session_version
            )
            VALUES (?, 1, 1)
            """,
            (admin_id,)
        )

        conn.execute(
            """
            INSERT INTO admin_audit_logs
            (
                admin_id,
                action,
                target_type,
                target_id
            )
            VALUES (
                ?,
                'ADMIN_ACCOUNT_CREATED',
                'ACCOUNT',
                ?
            )
            """,
            (admin_id, admin_id)
        )

        conn.commit()

        print("\n[ADMIN] Private account created.")
        print("[ADMIN] Use your credentials to log in.")

    except Exception:

        conn.rollback()
        raise

    finally:

        conn.close()


# ============================================================
# MAIN DATABASE INITIALIZATION
# ============================================================

def init_db():

    if not SCHEMA_PATH.is_file():

        raise FileNotFoundError(
            f"Database schema not found: {SCHEMA_PATH}"
        )

    Path(DB_PATH).parent.mkdir(
        parents=True,
        exist_ok=True
    )

    conn = get_connection()

    try:

        schema_sql = SCHEMA_PATH.read_text(
            encoding="utf-8"
        )

        conn.executescript(schema_sql)

        conn.execute("BEGIN IMMEDIATE")

        migrate_database(conn)

        migrate_accounts(conn)
        from config import WELCOME_BONUS_PAISE
        conn.execute("INSERT OR IGNORE INTO user_wallets(user_id,balance_paise) SELECT id,? FROM users WHERE lower(role)='user'", (WELCOME_BONUS_PAISE,))

        seed_parking_slots(conn)
        conn.execute("UPDATE prototype_gate_cycles SET state='FAILED',finished_at=CURRENT_TIMESTAMP WHERE state='PENDING'")
        conn.execute("UPDATE parking_slots SET status='Unknown',distance_cm=NULL,last_sensor_update=NULL")
        conn.execute("UPDATE slot_sensor_state SET physical_status='Unknown',distance_cm=NULL,last_update=NULL")

        seed_settings(conn)

        seed_prototype_station(conn)

        conn.commit()

        admin_count = conn.execute(
            """
            SELECT COUNT(*) AS total

            FROM users u

            JOIN account_security a
                ON u.id = a.user_id

            WHERE lower(u.role) = 'admin'
            AND a.is_active = 1
            """
        ).fetchone()["total"]

        if admin_count == 0:

            print(
                "[ADMIN] No active administrator configured."
            )

            print(
                "[ADMIN] Run seed_data.py --create-admin "
                "during private setup."
            )

        print("[DB] Database initialization complete.")

    except Exception:

        conn.rollback()

        print("[DB] Database initialization failed.")

        raise

    finally:

        conn.close()


# ============================================================
# COMMAND LINE INTERFACE
# ============================================================

if __name__ == "__main__":

    parser = argparse.ArgumentParser(
        description="ParkSphere Database Setup"
    )

    parser.add_argument(
        "--create-admin",
        action="store_true",
        help="Create a private administrator account"
    )

    args = parser.parse_args()

    try:

        if args.create_admin:

            create_private_admin()

        else:

            init_db()

    except (ValueError, sqlite3.Error, OSError) as error:

        print(f"[ERROR] {error}")

        raise SystemExit(1)


# ============================================================
# END OF PARKSPHERE DATABASE INITIALIZER
# ============================================================
