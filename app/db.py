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
            created_at TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'active',
            void_reason TEXT,
            voided_at TEXT
        )
        """
    )
    # Upgrade databases created with the old schema. ALTER TABLE ADD COLUMN
    # keeps every existing row; its DEFAULT makes old records active.
    columns = {row["name"] for row in conn.execute("PRAGMA table_info(receipts)")}
    if "status" not in columns:
        conn.execute(
            "ALTER TABLE receipts ADD COLUMN status TEXT NOT NULL DEFAULT 'active'"
        )
    if "void_reason" not in columns:
        conn.execute("ALTER TABLE receipts ADD COLUMN void_reason TEXT")
    if "voided_at" not in columns:
        conn.execute("ALTER TABLE receipts ADD COLUMN voided_at TEXT")
    # A clean database gets a UNIQUE guard on the number. The legacy database
    # already holds four rows numbered YASS-R-1000, so creating the index there
    # would stop the service from starting; it can be added once the migration
    # has repaired those rows.
    duplicate = conn.execute(
        "SELECT receipt_no FROM receipts GROUP BY receipt_no HAVING COUNT(*) > 1 LIMIT 1"
    ).fetchone()
    if duplicate is None:
        conn.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS ux_receipts_receipt_no ON receipts (receipt_no)"
        )
    conn.commit()
    conn.close()


def _next_number(conn):
    row = conn.execute(
        "SELECT MAX(CAST(SUBSTR(receipt_no, ?) AS INTEGER)) AS last FROM receipts",
        (len(PREFIX) + 1,),
    ).fetchone()
    if not row["last"]:
        return f"{PREFIX}1"
    return f"{PREFIX}{int(row['last']) + 1}"


def next_receipt_number(db_path=None):
    """Return the next receipt number, e.g. YASS-R-1001."""
    conn = get_connection(db_path)
    try:
        return _next_number(conn)
    finally:
        conn.close()


def create_receipt(render, db_path=None):
    """Allocate a number, render the document and store the row atomically.

    ``render(receipt_no)`` must return ``(context, path)``. The number lookup
    and the INSERT share one ``BEGIN IMMEDIATE`` transaction, which SQLite uses
    to serialise writers, so two simultaneous requests cannot read the same
    last number. If rendering fails the transaction is rolled back and the
    number is not consumed.
    """
    conn = get_connection(db_path)
    try:
        conn.execute("BEGIN IMMEDIATE")
        receipt_no = _next_number(conn)
        ctx, path = render(receipt_no)
        conn.execute(
            "INSERT INTO receipts (receipt_no, donor_name, payment_method, total, file_path, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (
                receipt_no,
                ctx["donor_name"],
                ctx["payment_method"],
                ctx["payable"],
                str(path),
                datetime.now().isoformat(),
            ),
        )
        conn.commit()
        return receipt_no, ctx, path
    except BaseException:
        conn.rollback()
        raise
    finally:
        conn.close()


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


def void_receipt(receipt_no, reason, db_path=None):
    """Mark a receipt as void, keeping its row and number.

    Returns "voided", "already_void" or "not_found".
    """
    conn = get_connection(db_path)
    try:
        cur = conn.execute(
            "UPDATE receipts SET status = 'void', void_reason = ?, voided_at = ? "
            "WHERE receipt_no = ? AND status = 'active'",
            (reason, datetime.now().isoformat(), receipt_no),
        )
        conn.commit()
        if cur.rowcount:
            return "voided"
        found = conn.execute(
            "SELECT 1 FROM receipts WHERE receipt_no = ?", (receipt_no,)
        ).fetchone()
        return "already_void" if found else "not_found"
    finally:
        conn.close()
