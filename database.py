# ============================================================
# ParkSphere - SQLite Database Connection
# ============================================================

import sqlite3
import config

DB_TYPE = "sqlite"
DB_PATH = str(config.DATABASE_PATH)


def get_connection():

    conn = sqlite3.connect(
        DB_PATH,
        timeout=30,
        check_same_thread=False
    )

    conn.row_factory = sqlite3.Row

    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA busy_timeout = 30000;")

    return conn


def execute_query(
    query,
    params=(),
    fetch_one=False,
    fetch_all=False,
    commit=False
):

    conn = get_connection()
    cursor = conn.cursor()

    try:
        cursor.execute(query, params)

        if commit:
            conn.commit()
            return cursor.lastrowid

        if fetch_one:
            row = cursor.fetchone()
            return dict(row) if row else None

        if fetch_all:
            rows = cursor.fetchall()
            return [dict(row) for row in rows]

        return None

    except Exception:
        conn.rollback()
        raise

    finally:
        cursor.close()
        conn.close()
