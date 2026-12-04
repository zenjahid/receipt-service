"""The one-time repair for receipt numbers that were handed out twice."""

import shutil
from pathlib import Path

import pytest

from app import db
from app.repair import repair_duplicate_numbers

LEGACY_DB = Path(__file__).resolve().parent.parent / "sample_data" / "legacy_receipts.db"


@pytest.fixture
def legacy(tmp_path):
    f = tmp_path / "legacy.db"
    shutil.copyfile(LEGACY_DB, f)
    db.init_db(f)
    return f


def rows_by_id(db_path):
    return {row["id"]: row for row in db.list_receipts(db_path=db_path)}


def test_a_dry_run_changes_nothing(legacy):
    before = rows_by_id(legacy)

    result = repair_duplicate_numbers(legacy)

    assert result["applied"] is False
    assert result["backup"] is None
    assert [(c["id"], c["new_receipt_no"]) for c in result["changed"]] == [
        (5, "YASS-R-1001"),
        (6, "YASS-R-1002"),
        (7, "YASS-R-1003"),
    ]
    assert rows_by_id(legacy) == before
    assert list(legacy.parent.glob("legacy.db.backup-*")) == []
    assert result["unique_index"] is False


def test_applying_renumbers_the_extra_rows_and_keeps_every_record(legacy):
    before = rows_by_id(legacy)

    result = repair_duplicate_numbers(legacy, apply=True)

    after = rows_by_id(legacy)
    assert result["applied"] is True
    assert after.keys() == before.keys()  # nothing deleted
    assert [after[i]["receipt_no"] for i in sorted(after)] == [
        "YASS-R-997",
        "YASS-R-998",
        "YASS-R-999",
        "YASS-R-1000",
        "YASS-R-1001",
        "YASS-R-1002",
        "YASS-R-1003",
    ]
    # Everything except the number and the file name is untouched.
    for row_id, row in after.items():
        old = before[row_id]
        for field in ("donor_name", "payment_method", "total", "created_at", "donation_date"):
            assert row[field] == old[field], f"{field} changed on row {row_id}"
        assert row["status"] == "active"


def test_the_first_row_of_a_group_keeps_its_number(legacy):
    repair_duplicate_numbers(legacy, apply=True)
    keeper = rows_by_id(legacy)[4]
    assert keeper["receipt_no"] == "YASS-R-1000"
    assert keeper["donor_name"] == "Nusrat Jahan"


def test_the_repair_makes_the_numbers_unique_and_creates_the_index(legacy):
    result = repair_duplicate_numbers(legacy, apply=True)

    assert result["unique_index"] is True
    numbers = [row["receipt_no"] for row in db.list_receipts(db_path=legacy)]
    assert len(numbers) == len(set(numbers)) == 7


def test_a_backup_is_written_before_anything_changes(legacy):
    result = repair_duplicate_numbers(legacy, apply=True)

    backup = Path(result["backup"])
    assert backup.is_file()
    # The backup still holds the four duplicate rows.
    numbers = [row["receipt_no"] for row in db.list_receipts(db_path=backup)]
    assert numbers.count("YASS-R-1000") == 4


def test_each_renumbered_row_points_at_its_own_document(legacy):
    result = repair_duplicate_numbers(legacy, apply=True)

    for change in result["changed"]:
        assert change["file_path"] == "output/YASS-R-1000.docx"
        assert change["new_file_path"] == f"output/{change['new_receipt_no']}.docx"
    row = rows_by_id(legacy)[5]
    assert row["file_path"] == "output/YASS-R-1001.docx"


def test_running_it_again_finds_nothing_to_do(legacy):
    repair_duplicate_numbers(legacy, apply=True)
    backups = list(legacy.parent.glob("legacy.db.backup-*"))

    again = repair_duplicate_numbers(legacy, apply=True)

    assert again["applied"] is False
    assert again["changed"] == []
    assert list(legacy.parent.glob("legacy.db.backup-*")) == backups


def test_new_receipts_continue_after_the_repaired_numbers(legacy):
    repair_duplicate_numbers(legacy, apply=True)
    assert db.next_receipt_number(db_path=legacy) == "YASS-R-1004"


def test_it_works_on_a_database_the_service_has_never_opened(tmp_path):
    """The production copy may still have the old schema: no migration first."""
    f = tmp_path / "untouched.db"
    shutil.copyfile(LEGACY_DB, f)

    dry = repair_duplicate_numbers(f)
    assert [c["new_receipt_no"] for c in dry["changed"]] == [
        "YASS-R-1001",
        "YASS-R-1002",
        "YASS-R-1003",
    ]
    # The dry run reports the recording day, read without altering the schema.
    assert dry["changed"][0]["donation_date"] == "2026-11-04"

    repair_duplicate_numbers(f, apply=True)
    rows = db.list_receipts(db_path=f)
    assert len(rows) == 7
    assert {row["status"] for row in rows} == {"active"}
    assert db.next_receipt_number(db_path=f) == "YASS-R-1004"


def test_a_clean_database_needs_no_repair(tmp_path):
    f = tmp_path / "clean.db"
    db.init_db(f)
    db.save_receipt("YASS-R-1", "Donor", "CASH", 100.0, "output/YASS-R-1.docx", db_path=f)

    result = repair_duplicate_numbers(f, apply=True)

    assert result["applied"] is False
    assert result["changed"] == []
    assert result["rows"] == 1