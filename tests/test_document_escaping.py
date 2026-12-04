"""XML characters in donor text must be printed, not swallowed by the document."""

import zipfile

from docx import Document

import app.services as services
from app.services import build_context

BASE = {
    "donor_name": "Rahim Uddin",
    "email": None,
    "donation_date": "2026-12-03",
    "payment_method": "cash",
    "discount_percent": 10,
    "notes": "hello",
    "lines": [{"purpose": "Fund", "amount": 100, "quantity": 1}],
}


def _render(tmp_path, monkeypatch, **overrides):
    monkeypatch.setattr(services, "OUTPUT_DIR", tmp_path)
    data = dict(BASE)
    data.update(overrides)
    ctx = build_context(data, "YASS-R-99")
    path = services.render_receipt(ctx)
    return path, Document(str(path))


def test_special_characters_in_donor_name_are_printed(tmp_path, monkeypatch):
    path, doc = _render(tmp_path, monkeypatch, donor_name="A & B <C>")
    text = "\n".join(p.text for p in doc.paragraphs)
    assert "Received with thanks from: A & B <C>" in text
    # everything after the donor line must survive too
    assert "Payment method: CASH" in text
    assert "Amount payable: BDT 90.00" in text
    assert "In words: Taka Ninety Only" in text

    with zipfile.ZipFile(path) as z:
        xml = z.read("word/document.xml").decode("utf-8")
    assert "A &amp; B &lt;C&gt;" in xml


def test_special_characters_in_purpose_are_printed(tmp_path, monkeypatch):
    _, doc = _render(
        tmp_path, monkeypatch, lines=[{"purpose": "P & Q <R>", "amount": 100, "quantity": 1}]
    )
    cells = [c.text for table in doc.tables for row in table.rows for c in row.cells]
    assert "P & Q <R>" in cells


def test_special_characters_in_notes_are_printed(tmp_path, monkeypatch):
    _, doc = _render(tmp_path, monkeypatch, notes="a & b <c>")
    text = "\n".join(p.text for p in doc.paragraphs)
    assert "Notes: a & b <c>" in text