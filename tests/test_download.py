"""GET /receipts/{receipt_no}/download returns that receipt's Word file."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import db, services

BODY = {
    "donor_name": "Rahim Uddin",
    "email": "rahim@example.com",
    "donation_date": "2026-12-03",
    "payment_method": "bkash",
    "discount_percent": 0,
    "lines": [{"purpose": "Fund", "amount": 100, "quantity": 1}],
}


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db")
    db.init_db()
    out = tmp_path / "output"
    monkeypatch.setattr(services, "OUTPUT_DIR", out)
    from app import main

    monkeypatch.setattr(main, "OUTPUT_DIR", out)
    monkeypatch.setattr(main, "OUTPUT_ROOT", out.resolve())
    monkeypatch.setattr(main, "BASE_DIR", tmp_path)
    return TestClient(main.app)


def _create(client):
    response = client.post("/receipts", json=BODY)
    assert response.status_code == 200, response.text
    return response.json()["receipt_no"]


def test_download_returns_the_receipt_file(client):
    receipt_no = _create(client)

    response = client.get(f"/receipts/{receipt_no}/download")
    assert response.status_code == 200, response.text
    written = (services.OUTPUT_DIR / f"{receipt_no}.docx").read_bytes()
    assert response.content == written
    assert response.content[:2] == b"PK"  # a .docx is a zip archive
    assert f"{receipt_no}.docx" in response.headers["content-disposition"]


def test_download_of_a_voided_receipt_still_works(client):
    receipt_no = _create(client)
    assert client.post(f"/receipts/{receipt_no}/void", json={"reason": "Duplicate"}).status_code == 200

    response = client.get(f"/receipts/{receipt_no}/download")
    assert response.status_code == 200
    assert response.content[:2] == b"PK"


def test_download_of_an_unknown_receipt_returns_404(client):
    response = client.get("/receipts/YASS-R-999/download")
    assert response.status_code == 404
    assert response.json()["detail"] == "receipt not found"


def test_download_returns_404_when_the_file_is_gone(client):
    receipt_no = _create(client)
    (services.OUTPUT_DIR / f"{receipt_no}.docx").unlink()

    response = client.get(f"/receipts/{receipt_no}/download")
    assert response.status_code == 404
    assert response.json()["detail"] == "receipt file is missing"


def test_download_reads_the_relative_path_of_an_old_row(client, tmp_path):
    # Rows written before this change hold 'output/YASS-R-997.docx'.
    old_file = tmp_path / "output" / "YASS-R-997.docx"
    old_file.parent.mkdir(parents=True, exist_ok=True)
    old_file.write_bytes(b"old receipt bytes")
    db.save_receipt("YASS-R-997", "Tanvir Ahmed", "CASH", 1500.0, "output/YASS-R-997.docx")

    response = client.get("/receipts/YASS-R-997/download")
    assert response.status_code == 200
    assert response.content == b"old receipt bytes"


@pytest.mark.parametrize("stored", ["../secret.txt", "output/../secret.txt", "C:/Windows/win.ini"])
def test_download_refuses_a_path_outside_output(client, tmp_path, stored):
    # A wrong or hostile file_path in the row must not hand out another file.
    (tmp_path / "secret.txt").write_text("private")
    (tmp_path / "output").mkdir(exist_ok=True)
    db.save_receipt("YASS-R-997", "Someone", "CASH", 1.0, stored)

    response = client.get("/receipts/YASS-R-997/download")
    assert response.status_code == 404
    assert response.json()["detail"] == "receipt file is missing"
