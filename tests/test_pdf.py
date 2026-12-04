"""POST /receipts can also return a PDF next to the Word receipt."""

import base64
import re
import zlib
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import db, services

BODY = {
    "donor_name": "Nusrat Jahan",
    "email": "nusrat@example.com",
    "tax_certificate_no": "NBR-TX-2026-0419",
    "donation_date": "2026-12-02",
    "payment_method": "bank",
    "discount_percent": 10,
    "notes": "Monthly pledge",
    "lines": [
        {"purpose": "Scholarship fund", "amount": 10000, "quantity": 1},
        {"purpose": "Library", "amount": 1015.5, "quantity": 2},
    ],
}


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db")
    db.init_db()
    out = tmp_path / "output"
    monkeypatch.setattr(services, "OUTPUT_DIR", out)
    from app import main

    monkeypatch.setattr(main, "OUTPUT_DIR", out)
    return TestClient(main.app, raise_server_exceptions=False)


def pdf_text(path):
    """The text a reader would see, from ReportLab's ASCII85+Flate streams."""
    raw = path.read_bytes()
    chunks = []
    for match in re.finditer(rb"stream\r?\n", raw):
        if raw[max(0, match.start() - 3) : match.start()] == b"end":
            continue  # that was "endstream"
        blob = raw[match.end() : raw.find(b"endstream", match.end())].strip()
        blob = blob.removeprefix(b"<~").removesuffix(b"~>")
        try:
            blob = base64.a85decode(blob)
        except ValueError:
            pass
        try:
            blob = zlib.decompress(blob)
        except zlib.error:
            pass
        chunks.append(blob)
    text = b"\n".join(chunks)
    # A run is split at an escaped character; join the pieces back together.
    text = re.sub(rb"\)\s*Tj\s*\(", b"", text)
    return text.replace(rb"\(", b"(").replace(rb"\)", b")")


def test_a_pdf_is_written_when_it_is_asked_for(client):
    response = client.post("/receipts", json={**BODY, "pdf": True})
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["pdf"].endswith(f"{body['receipt_no']}.pdf")

    pdf = Path(body["pdf"])
    assert pdf.is_file()
    assert pdf.read_bytes().startswith(b"%PDF")
    assert pdf.read_bytes().rstrip().endswith(b"%%EOF")


def test_no_pdf_is_written_without_the_flag(client):
    response = client.post("/receipts", json=BODY)
    assert response.status_code == 200, response.text
    assert response.json()["pdf"] is None
    assert list(services.OUTPUT_DIR.glob("*.pdf")) == []


def test_the_pdf_says_the_same_as_the_word_receipt(client):
    receipt_no = client.post("/receipts", json={**BODY, "pdf": True}).json()["receipt_no"]
    text = pdf_text(services.OUTPUT_DIR / f"{receipt_no}.pdf")

    for expected in [
        b"Donation Receipt",
        b"Youth Advancement Sontek Society",
        f"Receipt No: {receipt_no}".encode(),
        b"Date: 02/12/2026",
        b"Received with thanks from: Nusrat Jahan",
        b"Tax Exemption Certificate No: NBR-TX-2026-0419",
        b"Payment method: BANK",
        b"Scholarship fund",
        b"Library",
        b"10,000.00",
        b"2,031.00",
        b"Subtotal",
        b"Discount: 10",
        b"Amount payable: BDT 10,827.90",
        b"Ten Thousand Eight Hundred Twenty Seven and Ninety Paisa",
        b"Notes: Monthly pledge",
        b"This is a system-generated receipt.",
    ]:
        assert expected in text, f"{expected!r} is missing from the PDF"


def test_the_pdf_survives_markup_characters(client):
    body = {**BODY, "pdf": True, "donor_name": "A & B <C>", "notes": "P & Q"}
    body["lines"] = [{"purpose": "Books & pens", "amount": 500, "quantity": 1}]
    response = client.post("/receipts", json=body)
    assert response.status_code == 200, response.text

    text = pdf_text(services.OUTPUT_DIR / f"{response.json()['receipt_no']}.pdf")
    assert b"Received with thanks from: A & B <C>" in text
    assert b"Notes: P & Q" in text
    assert b"Books & pens" in text


def test_a_pdf_failure_leaves_no_record_and_no_number(client, monkeypatch):
    from app import main

    def broken(docx_path, pdf_path):
        raise RuntimeError("pdf renderer failed")

    monkeypatch.setattr(main, "render_receipt_pdf", broken)
    response = client.post("/receipts", json={**BODY, "pdf": True})

    assert response.status_code == 500
    assert db.list_receipts() == []
    assert db.next_receipt_number() == "YASS-R-1"