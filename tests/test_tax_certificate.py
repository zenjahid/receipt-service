"""The tax exemption line must appear only when a certificate number is given."""

from docx import Document

import app.services as services
from app.services import build_context

BASE = {
    "donor_name": "Nusrat Jahan",
    "email": None,
    "donation_date": "2026-12-02",
    "payment_method": "bank",
    "discount_percent": 0,
    "notes": None,
    "lines": [{"purpose": "Fund", "amount": 100, "quantity": 1}],
}


def _render(tmp_path, monkeypatch, **overrides):
    monkeypatch.setattr(services, "OUTPUT_DIR", tmp_path)
    data = dict(BASE)
    data.update(overrides)
    ctx = build_context(data, "YASS-R-99")
    path = services.render_receipt(ctx)
    return Document(str(path))


def test_tax_line_appears_directly_under_the_donor_name(tmp_path, monkeypatch):
    doc = _render(tmp_path, monkeypatch, tax_certificate_no="NBR-TX-2026-0419")
    texts = [p.text for p in doc.paragraphs]
    donor = next(i for i, t in enumerate(texts) if t.startswith("Received with thanks from:"))
    assert texts[donor + 1] == "Tax Exemption Certificate No: NBR-TX-2026-0419"


def test_no_tax_line_and_no_empty_line_when_not_provided(tmp_path, monkeypatch):
    doc = _render(tmp_path, monkeypatch)
    texts = [p.text for p in doc.paragraphs]
    donor = next(i for i, t in enumerate(texts) if t.startswith("Received with thanks from:"))
    assert "Tax Exemption" not in "\n".join(texts)
    assert texts[donor + 1] == "Payment method: BANK"


def test_blank_tax_number_is_treated_as_not_provided(tmp_path, monkeypatch):
    doc = _render(tmp_path, monkeypatch, tax_certificate_no="   ")
    assert "Tax Exemption" not in "\n".join(p.text for p in doc.paragraphs)