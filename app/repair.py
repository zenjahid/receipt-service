"""One-time repair for receipt numbers that were handed out more than once.

The old numbering bug (CHANGES.md, bug 7) let several donations share one
number, and the number is also the file name, so those receipts overwrote
each other's Word file. Every row still holds its own donor, amount and date,
so the numbers can be repaired without touching any of that: the oldest row of
a group keeps the number it has, and the others are given the next free
numbers in the order they were created. Nothing is deleted.

The documents cannot be repaired the same way — the row never stored the line
items, so a renumbered receipt has no file to point at. Its path is moved to
its new number, where no file exists, so a download fails cleanly instead of
serving a different donor's receipt. The report names those receipts so they
can be re-issued.
"""

import shutil
from datetime import datetime
from pathlib import Path

from app.db import PREFIX, get_connection, init_db, next_number


def _duplicate_numbers(conn):
    rows = conn.execute(
        "SELECT receipt_no FROM receipts GROUP BY receipt_no "
        "HAVING COUNT(*) > 1 ORDER BY receipt_no"
    ).fetchall()
    return [row["receipt_no"] for row in rows]


def _new_file_path(stored, new_number):
    """The path that row's own document would have, with the same folder."""
    if not stored:
        return None
    return (Path(stored).parent / f"{new_number}.docx").as_posix()


def _donation_date_column(conn):
    """``donation_date`` where the database has it, else the day it was recorded.

    The script has to work on a database the service has never opened, so it
    cannot assume the migration has run. Reading must stay read-only, so the
    old schema is handled with an expression instead of an ALTER TABLE.
    """
    columns = {row["name"] for row in conn.execute("PRAGMA table_info(receipts)")}
    if "donation_date" in columns:
        return "donation_date AS donation_date"
    return "date(created_at) AS donation_date"


def _plan(conn):
    """What would change, without changing anything."""
    changes = []
    duplicates = _duplicate_numbers(conn)
    if not duplicates:
        return changes
    following = int(next_number(conn)[len(PREFIX):])
    date_column = _donation_date_column(conn)
    for receipt_no in duplicates:
        rows = conn.execute(
            f"SELECT id, donor_name, total, file_path, {date_column} FROM receipts "
            "WHERE receipt_no = ? ORDER BY id",
            (receipt_no,),
        ).fetchall()
        for extra in rows[1:]:
            new_number = f"{PREFIX}{following}"
            following += 1
            changes.append(
                {
                    "id": extra["id"],
                    "receipt_no": receipt_no,
                    "new_receipt_no": new_number,
                    "donor_name": extra["donor_name"],
                    "total": extra["total"],
                    "donation_date": extra["donation_date"],
                    "file_path": extra["file_path"],
                    "new_file_path": _new_file_path(extra["file_path"], new_number),
                }
            )
    return changes


def _backup(db_path):
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    backup = db_path.with_name(f"{db_path.name}.backup-{stamp}")
    shutil.copyfile(db_path, backup)
    return backup


def _unique_index_exists(conn):
    row = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'index' AND name = 'ux_receipts_receipt_no'"
    ).fetchone()
    return row is not None


def repair_duplicate_numbers(db_path, apply=False):
    """Report (and with ``apply``, repair) receipts that share a number.

    ``apply=False`` is the default and writes nothing, so the script is safe to
    run on the production copy. With ``apply=True`` the database file is copied
    to a timestamped backup first, then the extra rows are renumbered inside one
    ``BEGIN IMMEDIATE`` transaction. The row count must be the same before and
    after, and the ``UNIQUE`` index is created once the numbers are unique.
    """
    db_path = Path(db_path)
    conn = get_connection(db_path)
    try:
        rows_before = conn.execute("SELECT COUNT(*) AS n FROM receipts").fetchone()["n"]
        changes = _plan(conn)
        result = {
            "applied": False,
            "backup": None,
            "rows": rows_before,
            "changed": changes,
            "unique_index": _unique_index_exists(conn),
        }
        if not changes or not apply:
            return result

        result["backup"] = str(_backup(db_path))
        conn.execute("BEGIN IMMEDIATE")
        # Re-read under the write lock: the plan must describe the database
        # being written, not the one that was read a moment ago.
        changes = _plan(conn)
        for change in changes:
            conn.execute(
                "UPDATE receipts SET receipt_no = ?, file_path = ? WHERE id = ?",
                (change["new_receipt_no"], change["new_file_path"], change["id"]),
            )
        rows_after = conn.execute("SELECT COUNT(*) AS n FROM receipts").fetchone()["n"]
        if rows_after != rows_before:
            conn.rollback()
            raise RuntimeError(
                f"row count changed from {rows_before} to {rows_after}; "
                f"nothing was written, backup is {result['backup']}"
            )
        conn.commit()
        result.update(applied=True, changed=changes, rows=rows_after)
    finally:
        conn.close()

    # The duplicate check in init_db() blocked the UNIQUE index until now.
    init_db(db_path)
    conn = get_connection(db_path)
    try:
        result["unique_index"] = _unique_index_exists(conn)
    finally:
        conn.close()
    return result