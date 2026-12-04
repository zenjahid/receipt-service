"""Invalid requests must be rejected with 422 before a receipt is made."""

import json
from datetime import date, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import db, services

INVALID_SAMPLE = Path(__file__).resolve().parent.parent / "sample_data" / "receipt_invalid.json"


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db")
    db.init_db()
    monkeypatch.setattr(services, "OUTPUT_DIR", tmp_path / "output")
    from app.main import app

    return TestClient(app)


def _body(**overrides):
    body = {
        "donor_name": "Rahim Uddin",
        "email": "rahim@example.com",
        "donation_date": "2026-12-03",
        "payment_method": "bkash",
        "discount_percent": 0,
        "notes": "ok",
        "lines": [{"purpose": "Fund", "amount": 100, "quantity": 1}],
    }
    body.update(overrides)
    return body


@pytest.mark.parametrize(
    "changes",
    [
        {"donor_name": "   "},
        {"email": "not-an-email"},
        {"donation_date": "2026-02-30"},
        {"donation_date": "2026-2-3"},
        {"donation_date": "0001-01-01"},
        {"donation_date": (date.today() + timedelta(days=1)).isoformat()},
        {"payment_method": "crypto"},
        {"payment_method": ""},
        {"discount_percent": -1},
        {"discount_percent": 80},
        {"lines": []},
        {"lines": [{"purpose": "Fund", "amount": 0, "quantity": 1}]},
        {"lines": [{"purpose": "Fund", "amount": -500, "quantity": 1}]},
        {"lines": [{"purpose": "Fund", "amount": 100, "quantity": 0}]},
        {"lines": [{"purpose": "   ", "amount": 100, "quantity": 1}]},
        {"lines": [{"purpose": "Fund", "amount": 1e30, "quantity": 1}]},
        {"lines": [{"purpose": "Fund", "amount": 1_000_000_000, "quantity": 1_000_000}]},
    ],
)
def test_invalid_request_returns_422_and_stores_nothing(client, changes):
    response = client.post("/receipts", json=_body(**changes))
    assert response.status_code == 422, response.text
    assert db.list_receipts() == []


def test_receipt_invalid_sample_is_rejected(client):
    response = client.post("/receipts", json=json.loads(INVALID_SAMPLE.read_text()))
    assert response.status_code == 422


def test_nan_and_infinity_are_rejected(client):
    for bad in ("NaN", "Infinity"):
        raw = json.dumps(_body()).replace('"amount": 100', f'"amount": {bad}')
        response = client.post(
            "/receipts", content=raw, headers={"content-type": "application/json"}
        )
        assert response.status_code == 422, response.text
        assert "detail" in response.json()
    assert db.list_receipts() == []


def test_valid_request_still_creates_a_receipt(client):
    response = client.post(
        "/receipts",
        json=_body(donor_name="  Rahim Uddin  ", payment_method="CASH"),
    )
    assert response.status_code == 200, response.text
    rows = db.list_receipts()
    assert len(rows) == 1
    assert rows[0]["donor_name"] == "Rahim Uddin"
    assert rows[0]["payment_method"] == "CASH"


def test_discount_of_50_is_allowed(client):
    response = client.post("/receipts", json=_body(discount_percent=50))
    assert response.status_code == 200, response.text