"""The finance report: active receipts per payment method in a date range."""

import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import db, services

LEGACY_DB = Path(__file__).resolve().parent.parent / "sample_data" / "legacy_receipts.db"


def body(donation_date, method="bank", amount=1000):
    return {
        "donor_name": "Rahim Uddin",
        "email": "rahim@example.com",
        "donation_date": donation_date,
        "payment_method": method,
        "discount_percent": 0,
        "lines": [{"purpose": "Fund", "amount": amount, "quantity": 1}],
    }


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db")
    db.init_db()
    monkeypatch.setattr(services, "OUTPUT_DIR", tmp_path / "output")
    from app.main import app

    return TestClient(app)


def report(client, start, end):
    response = client.get("/reports/donations", params={"from": start, "to": end})
    assert response.status_code == 200, response.text
    return {m["payment_method"]: m for m in response.json()["payment_methods"]}


def test_report_counts_active_receipts_per_method(client):
    client.post("/receipts", json=body("2026-11-01", "cash", 1000))
    client.post("/receipts", json=body("2026-11-02", "cash", 250.5))
    client.post("/receipts", json=body("2026-11-03", "bkash", 2000))

    response = client.get(
        "/reports/donations", params={"from": "2026-11-01", "to": "2026-11-30"}
    )
    assert response.status_code == 200, response.text
    payload = response.json()
    by_method = {m["payment_method"]: m for m in payload["payment_methods"]}

    assert by_method["cash"] == {
        "payment_method": "cash",
        "receipt_count": 2,
        "total_amount": 1250.5,
    }
    assert by_method["bkash"]["receipt_count"] == 1
    assert by_method["bkash"]["total_amount"] == 2000
    # A method with nothing in the range is still reported, with a count of 0.
    assert by_method["bank"] == {
        "payment_method": "bank",
        "receipt_count": 0,
        "total_amount": 0,
    }
    assert payload["total_receipts"] == 3
    assert payload["total_amount"] == 3250.5
    assert (payload["from"], payload["to"]) == ("2026-11-01", "2026-11-30")


def test_voided_receipts_are_not_counted(client):
    client.post("/receipts", json=body("2026-11-05", "bank", 1000))
    gone = client.post("/receipts", json=body("2026-11-06", "bank", 9000)).json()["receipt_no"]
    assert client.post(f"/receipts/{gone}/void", json={"reason": "Duplicate"}).status_code == 200

    bank = report(client, "2026-11-01", "2026-11-30")["bank"]
    assert bank["receipt_count"] == 1
    assert bank["total_amount"] == 1000


def test_the_range_includes_both_ends(client):
    client.post("/receipts", json=body("2026-11-29", "cash", 400))
    client.post("/receipts", json=body("2026-11-30", "cash", 100))
    client.post("/receipts", json=body("2026-12-01", "cash", 200))
    client.post("/receipts", json=body("2026-12-02", "cash", 800))

    cash = report(client, "2026-11-30", "2026-12-01")["cash"]
    assert cash["receipt_count"] == 2
    assert cash["total_amount"] == 300


def test_the_report_uses_the_donation_date_not_the_recording_date(client):
    client.post("/receipts", json=body("2026-09-15", "bkash", 1500))

    assert report(client, "2026-09-01", "2026-09-30")["bkash"]["receipt_count"] == 1
    assert report(client, "2026-12-01", "2026-12-31")["bkash"]["receipt_count"] == 0


def test_totals_are_rounded_to_two_decimals(client):
    client.post("/receipts", json=body("2026-11-10", "cash", 0.1))
    client.post("/receipts", json=body("2026-11-11", "cash", 0.2))

    assert report(client, "2026-11-01", "2026-11-30")["cash"]["total_amount"] == 0.3


@pytest.mark.parametrize(
    "params",
    [
        {"from": "2026-13-01", "to": "2026-12-31"},
        {"from": "2026-02-30", "to": "2026-12-31"},
        {"from": "01/09/2026", "to": "2026-12-31"},
        {"from": "2026-12-31", "to": "2026-09-01"},
        {"from": "2026-09-01"},
        {"to": "2026-12-31"},
    ],
)
def test_a_bad_range_returns_422_with_a_message(client, params):
    response = client.get("/reports/donations", params=params)
    assert response.status_code == 422
    assert response.json()["detail"]


def test_the_legacy_database_reports_after_migration(tmp_path):
    f = tmp_path / "legacy.db"
    shutil.copyfile(LEGACY_DB, f)
    db.init_db(f)

    rows = db.list_receipts(db_path=f)
    assert len(rows) == 7
    # Old rows have no donation date, so the day they were recorded is used.
    assert [r["donation_date"] for r in rows] == [r["created_at"][:10] for r in rows]

    payload = db.donation_report("2026-09-01", "2026-12-31", db_path=f)
    by_method = {m["payment_method"]: m for m in payload["payment_methods"]}
    assert by_method["cash"] == {
        "payment_method": "cash",
        "receipt_count": 2,
        "total_amount": 1800,
    }
    assert by_method["bkash"]["receipt_count"] == 3
    assert by_method["bkash"]["total_amount"] == 5950
    assert by_method["bank"]["receipt_count"] == 2
    assert by_method["bank"]["total_amount"] == 12500
    assert payload["total_receipts"] == 7
    assert payload["total_amount"] == 20250
