"""Receipt numbers must stay unique when requests arrive at the same time."""

import shutil
import threading
import time
from pathlib import Path

import pytest

from app import db

LEGACY_DB = Path(__file__).resolve().parent.parent / "sample_data" / "legacy_receipts.db"


def _context(receipt_no):
    return {
        "receipt_no": receipt_no,
        "donor_name": "Donor",
        "payment_method": "CASH",
        "payable": 10.0,
    }


def test_parallel_requests_get_unique_numbers(tmp_path):
    f = tmp_path / "t.db"
    db.init_db(f)
    numbers = []
    errors = []
    lock = threading.Lock()

    def render(receipt_no):
        time.sleep(0.02)  # the time spent rendering the Word file
        return _context(receipt_no), tmp_path / f"{receipt_no}.docx"

    def worker():
        try:
            receipt_no, _, _ = db.create_receipt(render, db_path=f)
        except Exception as exc:  # surfaced through ``errors`` below
            with lock:
                errors.append(exc)
            return
        with lock:
            numbers.append(receipt_no)

    threads = [threading.Thread(target=worker) for _ in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert errors == []
    assert len(numbers) == 8
    assert sorted(numbers) == [f"YASS-R-{n}" for n in range(1, 9)]
    assert len(db.list_receipts(db_path=f)) == 8


def test_failed_render_stores_nothing_and_keeps_the_number(tmp_path):
    f = tmp_path / "t.db"
    db.init_db(f)

    def render(receipt_no):
        raise RuntimeError("cannot render")

    with pytest.raises(RuntimeError):
        db.create_receipt(render, db_path=f)

    assert db.list_receipts(db_path=f) == []
    assert db.next_receipt_number(db_path=f) == "YASS-R-1"


def test_numbering_continues_on_the_legacy_database(tmp_path):
    # The production copy already has four receipts numbered YASS-R-1000.
    f = tmp_path / "legacy.db"
    shutil.copyfile(LEGACY_DB, f)
    db.init_db(f)  # must not fail on the duplicate numbers

    def render(receipt_no):
        return _context(receipt_no), tmp_path / f"{receipt_no}.docx"

    receipt_no, _, _ = db.create_receipt(render, db_path=f)

    assert receipt_no == "YASS-R-1001"
    assert len(db.list_receipts(db_path=f)) == 8