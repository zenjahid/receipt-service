"""Builds the receipt context and renders the Word receipt."""

from pathlib import Path

from docxtpl import DocxTemplate

from app.utils import (
    amount_in_words,
    apply_discount,
    calculate_subtotal,
    format_money,
    line_total,
    parse_date,
)

BASE_DIR = Path(__file__).resolve().parent.parent
TEMPLATE_PATH = BASE_DIR / "templates" / "receipt_template.docx"
OUTPUT_DIR = BASE_DIR / "output"

def build_context(data, receipt_no):
    lines = []
    for l in data["lines"]:
        lines.append({
            "purpose": l["purpose"],
            "quantity": l["quantity"],
            "unit_amount": format_money(l["amount"]),
            "line_total": format_money(line_total(l)),
        })
    subtotal = calculate_subtotal(data["lines"])
    payable = apply_discount(subtotal, data.get("discount_percent"))
    ctx = {
        "receipt_no": receipt_no,
        "donor_name": data["donor_name"].strip(),
        "email": data.get("email") or "",
        "tax_certificate_no": (data.get("tax_certificate_no") or "").strip(),
        "donation_date": parse_date(data["donation_date"]),
        "donation_date_iso": data["donation_date"],
        "payment_method": data["payment_method"].upper(),
        "notes": (data.get("notes") or "").strip(),
        # The endpoint fills this in with the thank-you sentence (or the fixed
        # one); empty here, so the template's block is skipped for a caller
        # that only wanted the receipt.
        "thank_you_note": "",
        "lines": lines,
        "subtotal": format_money(subtotal),
        "discount_percent": data.get("discount_percent") or 0,
        "payable": payable,
        "payable_display": format_money(payable),
        "payable_words": amount_in_words(payable),
    }
    return ctx


def render_receipt(ctx):
    OUTPUT_DIR.mkdir(exist_ok=True)
    doc = DocxTemplate(str(TEMPLATE_PATH))
    doc.render(ctx, autoescape=True)
    out = OUTPUT_DIR / f"{ctx['receipt_no']}.docx"
    doc.save(str(out))
    return out
