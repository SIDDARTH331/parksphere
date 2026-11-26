import os
import sqlite3

DB_TYPE = os.environ.get("DB_TYPE", "sqlite")
DB_PATH = os.path.join(os.path.dirname(__file__), "smart_parking.db")

def get_connection():
    """
    Returns a database connection.
    Defaults to SQLite for instant plug-and-play operation.
    Can be switched to MySQL by setting DB_TYPE=mysql and providing credentials.
    """
    if DB_TYPE == "mysql":
        try:
            import mysql.connector
            connection = mysql.connector.connect(
                host=os.environ.get("MYSQL_HOST", "localhost"),
                user=os.environ.get("MYSQL_USER", "root"),
                password=os.environ.get("MYSQL_PASSWORD", "your_password"),
                database=os.environ.get("MYSQL_DATABASE", "smart_parking")
            )
            return connection
        except Exception as e:
            print(f"[Database] MySQL connection failed ({e}), falling back to SQLite.")

    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn

def execute_query(query, params=(), fetch_one=False, fetch_all=False, commit=False):
    """
    Helper function to execute SQL queries safely.
    """
    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(query, params)
        if commit:
            conn.commit()
            lastrowid = cursor.lastrowid
            return lastrowid
        if fetch_one:
            row = cursor.fetchone()
            return dict(row) if row else None
        if fetch_all:
            rows = cursor.fetchall()
            return [dict(r) for r in rows] if rows else []
        return None
    finally:
        cursor.close()
        conn.close()
