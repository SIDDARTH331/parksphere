
# ============================================================
# PARKSPHERE - SQLITE DATABASE CONNECTION
# Reliable | Concurrent | Offline Compatible
# ============================================================

import sqlite3

from contextlib import contextmanager
from pathlib import Path

import config


DB_TYPE = "sqlite"

DB_PATH = str(config.DATABASE_PATH)

DB_TIMEOUT = config.DATABASE_TIMEOUT


# ============================================================
# DATABASE CONNECTION
# ============================================================

def get_connection():

    Path(DB_PATH).parent.mkdir(
        parents=True,
        exist_ok=True
    )

    conn = sqlite3.connect(
        DB_PATH,
        timeout=DB_TIMEOUT
    )

    try:

        conn.row_factory = sqlite3.Row

        conn.execute("PRAGMA foreign_keys = ON;")

        conn.execute(
            f"PRAGMA busy_timeout = {int(DB_TIMEOUT * 1000)};"
        )

        conn.execute("PRAGMA journal_mode = WAL;")

        conn.execute("PRAGMA synchronous = FULL;")

        return conn

    except Exception:

        conn.close()

        raise


# ============================================================
# GENERAL DATABASE QUERY EXECUTION
# ============================================================

def execute_query(
    query,
    params=(),
    fetch_one=False,
    fetch_all=False,
    commit=False
):

    if fetch_one and fetch_all:

        raise ValueError(
            "Choose fetch_one or fetch_all, not both."
        )

    conn = get_connection()

    try:

        cursor = conn.execute(query, params)

        if fetch_one:

            row = cursor.fetchone()

            result = dict(row) if row else None

        elif fetch_all:

            result = [
                dict(row)
                for row in cursor.fetchall()
            ]

        elif commit:

            result = cursor.lastrowid

        else:

            result = None

        if commit:

            conn.commit()

        return result

    except Exception:

        conn.rollback()

        raise

    finally:

        conn.close()


# ============================================================
# ATOMIC DATABASE TRANSACTIONS
# ============================================================

@contextmanager
def transaction(immediate=True):

    conn = get_connection()

    try:

        if immediate:

            conn.execute("BEGIN IMMEDIATE")

        else:

            conn.execute("BEGIN")

        yield conn

        conn.commit()

    except Exception:

        conn.rollback()

        raise

    finally:

        conn.close()


# ============================================================
# DATABASE HEALTH CHECK
# ============================================================

def check_database():

    conn = None

    try:

        conn = get_connection()

        integrity = conn.execute(
            "PRAGMA quick_check;"
        ).fetchone()[0]

        journal_mode = conn.execute(
            "PRAGMA journal_mode;"
        ).fetchone()[0]

        foreign_keys = conn.execute(
            "PRAGMA foreign_keys;"
        ).fetchone()[0]

        return {

            "healthy": integrity == "ok",

            "database_type": DB_TYPE,

            "journal_mode": journal_mode,

            "foreign_keys_enabled": bool(foreign_keys),

            "integrity": integrity

        }

    except sqlite3.Error:

        return {

            "healthy": False,

            "database_type": DB_TYPE,

            "error": "Database connection or integrity check failed"

        }

    finally:

        if conn is not None:

            conn.close()


# ============================================================
# SAFE DATABASE BACKUP
# ============================================================

def backup_database(destination):

    destination = Path(destination).expanduser().resolve()

    if destination == Path(DB_PATH).resolve():

        raise ValueError(
            "Backup destination cannot be the active database."
        )

    if destination.exists():

        raise FileExistsError(
            "Backup destination already exists."
        )

    destination.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    source_conn = None
    backup_conn = None

    try:

        source_conn = get_connection()

        backup_conn = sqlite3.connect(
            str(destination),
            timeout=DB_TIMEOUT
        )

        source_conn.backup(backup_conn)

        backup_conn.commit()

        return str(destination)

    finally:

        if backup_conn is not None:

            backup_conn.close()

        if source_conn is not None:

            source_conn.close()


# ============================================================
# END OF PARKSPHERE DATABASE CONNECTION
# ============================================================
