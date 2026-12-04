"""SQLite storage for issued receipts."""

import sqlite3
from datetime import datetime
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent.parent / "receipts.db"
PREFIX = "YASS-R-"


def get_connection(db_path=None):
    conn = sqlite3.connect(db_path or DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db(db_path=None):
    conn = get_connection(db_path)
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS receipts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            receipt_no TEXT NOT NULL,
            donor_name TEXT NOT NULL,
            payment_method TEXT NOT NULL,
            total REAL NOT NULL,
            file_path TEXT,
            created_at TEXT NOT NULL
        )
        """
    )
    conn.commit()
    conn.close()


def next_receipt_number(db_path=None):
    """Return the next receipt number, e.g. YASS-R-1001."""
    conn = get_connection(db_path)
    row = conn.execute(
        "SELECT MAX(CAST(SUBSTR(receipt_no, ?) AS INTEGER)) AS last FROM receipts",
        (len(PREFIX) + 1,),
    ).fetchone()
    conn.close()
    if not row["last"]:
        return f"{PREFIX}1"
    return f"{PREFIX}{int(row['last']) + 1}"


def save_receipt(receipt_no, donor_name, payment_method, total, file_path, db_path=None):
    conn = get_connection(db_path)
    cur = conn.execute(
        "INSERT INTO receipts (receipt_no, donor_name, payment_method, total, file_path, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (receipt_no, donor_name, payment_method, total, file_path, datetime.now().isoformat()),
    )
    conn.commit()
    new_id = cur.lastrowid
    conn.close()
    return new_id


def list_receipts(db_path=None):
    conn = get_connection(db_path)
    rows = conn.execute("SELECT * FROM receipts ORDER BY id DESC").fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_receipt(receipt_no, db_path=None):
    conn = get_connection(db_path)
    row = conn.execute("SELECT * FROM receipts WHERE receipt_no = ?", (receipt_no,)).fetchone()
    conn.close()
    return dict(row) if row else None
