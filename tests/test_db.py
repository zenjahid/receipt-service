from app import db


def test_receipt_numbers_continue_after_999(tmp_path):
    f = tmp_path / "t.db"
    db.init_db(f)
    for n in (998, 999, 1000, 1001):
        db.save_receipt(f"YASS-R-{n}", "Donor", "CASH", 10, None, db_path=f)
    assert db.next_receipt_number(db_path=f) == "YASS-R-1002"


def test_first_receipt_number(tmp_path):
    f = tmp_path / "t.db"
    db.init_db(f)
    assert db.next_receipt_number(db_path=f) == "YASS-R-1"
