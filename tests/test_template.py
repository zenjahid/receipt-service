"""Every variable used in the Word template must be provided by build_context."""

import re
import zipfile

from app.services import TEMPLATE_PATH, build_context

SAMPLE = {
    "donor_name": "Template Check Donor",
    "email": "a@b.com",
    "donation_date": "2026-12-02",
    "payment_method": "bank",
    "discount_percent": 5,
    "notes": "x",
    "tax_certificate_no": "NBR-1",
    "lines": [{"purpose": "Fund", "amount": 100, "quantity": 1}],
}


def _template_vars():
    with zipfile.ZipFile(TEMPLATE_PATH) as z:
        text = re.sub(r"<[^>]+>", "", z.read("word/document.xml").decode("utf-8"))
    return set(re.findall(r"\{\{\s*([\w\.]+)\s*\}\}", text))


def test_template_variables_exist():
    ctx = build_context(dict(SAMPLE), "YASS-R-9")
    line_keys = set(ctx["lines"][0])
    missing = [v for v in _template_vars()
               if (v.startswith("line.") and v.split(".", 1)[1] not in line_keys)
               or (not v.startswith("line.") and v not in ctx)]
    assert not missing, f"Template uses variables the code never provides: {missing}"
