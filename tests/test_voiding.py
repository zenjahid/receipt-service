"""Voiding receipts, and upgrading a database that uses the old schema."""

import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import db, services

LEGACY_DB = Path(__file__).resolve().parent.parent / "sample_data" / "legacy_receipts.db"

BODY = {
    "donor_name": "Rahim Uddin",
    "email": "rahim@example.com",
    "donation_date": "2026-12-03",
    "payment_method": "bkash",
    "discount_percent": 0,
    "notes": "ok",
    "lines": [{"purpose": "Fund", "amount": 100, "quantity": 1}],
}


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db")
    db.init_db()
    monkeypatch.setattr(services, "OUTPUT_DIR", tmp_path / "output")
    from app.main import app

    return TestClient(app)


def _create(client):
    response = client.post("/receipts", json=BODY)
    assert response.status_code == 200, response.text
    return response.json()["receipt_no"]


def test_voiding_keeps_the_record_number_and_reason(client):
    receipt_no = _create(client)

    response = client.post(f"/receipts/{receipt_no}/void", json={"reason": "Donor asked"})
    assert response.status_code == 200, response.text

    row = db.get_receipt(receipt_no)
    assert row["receipt_no"] == receipt_no
    assert row["status"] == "void"
    assert row["void_reason"] == "Donor asked"
    assert row["voided_at"]
    assert len(db.list_receipts()) == 1


def test_voiding_twice_returns_409(client):
    receipt_no = _create(client)
    assert client.post(f"/receipts/{receipt_no}/void", json={"reason": "First"}).status_code == 200
    response = client.post(f"/receipts/{receipt_no}/void", json={"reason": "Again"})
    assert response.status_code == 409


def test_voiding_unknown_receipt_returns_404(client):
    response = client.post("/receipts/YASS-R-999/void", json={"reason": "Missing"})
    assert response.status_code == 404


@pytest.mark.parametrize("body", [{}, {"reason": "   "}])
def test_void_requires_a_reason(client, body):
    receipt_no = _create(client)
    response = client.post(f"/receipts/{receipt_no}/void", json=body)
    assert response.status_code == 422
    assert db.get_receipt(receipt_no)["status"] == "active"


def test_a_voided_number_is_not_reused(client):
    first = _create(client)
    client.post(f"/receipts/{first}/void", json={"reason": "Voided"})
    second = _create(client)
    assert first == "YASS-R-1"
    assert second == "YASS-R-2"


def test_init_db_upgrades_the_legacy_schema_without_losing_rows(tmp_path):
    f = tmp_path / "legacy.db"
    shutil.copyfile(LEGACY_DB, f)

    db.init_db(f)
    db.init_db(f)  # running it twice must not duplicate or lose anything

    rows = db.list_receipts(db_path=f)
    assert len(rows) == 7
    assert {row["id"] for row in rows} == set(range(1, 8))
    assert {row["status"] for row in rows} == {"active"}
    assert {row["receipt_no"] for row in rows} == {
        "YASS-R-997",
        "YASS-R-998",
        "YASS-R-999",
        "YASS-R-1000",
    }
    assert db.next_receipt_number(db_path=f) == "YASS-R-1001"