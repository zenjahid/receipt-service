import math
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse

from app import db
from app.models import ReceiptRequest, VoidRequest, parse_iso_date
from app.notes import thank_you_note
from app.pdf import render_receipt_pdf
from app.services import BASE_DIR, OUTPUT_DIR, build_context, render_receipt
from app.utils import round_money

app = FastAPI(title="Donation Receipt Service")
OUTPUT_ROOT = OUTPUT_DIR.resolve()


def _output_file(stored):
    """Resolve a stored receipt path to a real file inside ``output/``, or None.

    Rows written before this change hold a path relative to the project
    (``output/YASS-R-997.docx``); newer rows hold an absolute one. Both are
    resolved and then confined to ``output/``, so a wrong or hostile value in
    the database cannot make the service hand out another file.
    """
    if not stored:
        return None
    path = Path(stored)
    if not path.is_absolute():
        path = BASE_DIR / path
    path = path.resolve()
    if not path.is_relative_to(OUTPUT_ROOT) or not path.is_file():
        return None
    return path

db.init_db()


def _json_safe(value):
    """NaN and Infinity cannot be serialised into a JSON response body."""
    if isinstance(value, float) and not math.isfinite(value):
        return str(value)
    if isinstance(value, dict):
        return {key: _json_safe(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_json_safe(item) for item in value]
    return value


@app.exception_handler(RequestValidationError)
async def validation_error_handler(request: Request, exc: RequestValidationError):
    return JSONResponse(
        status_code=422,
        content={"detail": _json_safe(jsonable_encoder(exc.errors()))},
    )


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/receipts")
def create_receipt(request: ReceiptRequest):
    data = request.model_dump()

    # Written before the database work starts: the transaction holds the write
    # lock, and a model call must not be inside it. The note always exists -
    # a fixed sentence when no model is set up - so it never blocks a receipt.
    note = thank_you_note(data)
    pdf_path = None

    def render(receipt_no):
        # Both files are written inside the database transaction, so a receipt
        # either has its documents and its row, or has neither.
        nonlocal pdf_path
        ctx = build_context(data, receipt_no)
        ctx["thank_you_note"] = note
        docx_path = render_receipt(ctx)
        if data.get("pdf"):
            pdf_path = render_receipt_pdf(docx_path, OUTPUT_DIR / f"{receipt_no}.pdf")
        return ctx, docx_path

    receipt_no, ctx, path = db.create_receipt(render)
    return {
        "receipt_no": receipt_no,
        "payable": ctx["payable_display"],
        "file": str(path),
        "pdf": str(pdf_path) if pdf_path else None,
        "thank_you_note": ctx["thank_you_note"],
    }


@app.get("/receipts")
def receipts():
    return db.list_receipts()


@app.post("/receipts/{receipt_no}/void")
def void_receipt(receipt_no: str, request: VoidRequest):
    result = db.void_receipt(receipt_no, request.reason)
    if result == "not_found":
        raise HTTPException(status_code=404, detail="receipt not found")
    if result == "already_void":
        raise HTTPException(status_code=409, detail="receipt is already void")
    return db.get_receipt(receipt_no)


@app.get("/reports/donations")
def donations_report(from_: str = Query(alias="from"), to: str = Query()):
    """Active receipts and their total per payment method, in an inclusive range."""
    try:
        start = parse_iso_date(from_, "from")
        end = parse_iso_date(to, "to")
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    if start > end:
        raise HTTPException(status_code=422, detail="from must not be after to")

    report = db.donation_report(start.isoformat(), end.isoformat())
    for method in report["payment_methods"]:
        method["total_amount"] = round_money(method["total_amount"])
    report["total_amount"] = round_money(report["total_amount"])
    return report


@app.get("/receipts/{receipt_no}/download")
def download_receipt(receipt_no: str):
    """Send the Word file of one receipt. A voided receipt still has its file."""
    row = db.get_receipt(receipt_no)
    if row is None:
        raise HTTPException(status_code=404, detail="receipt not found")
    path = _output_file(row["file_path"])
    if path is None:
        raise HTTPException(status_code=404, detail="receipt file is missing")
    return FileResponse(path, filename=f"{receipt_no}.docx")


@app.get("/files")
def get_file(name: str):
    """Download a generated receipt by its file name, e.g. /files?name=YASS-R-12.docx"""
    if Path(name).name != name:
        raise HTTPException(status_code=404)
    path = _output_file(OUTPUT_DIR / name)
    if path is None:
        raise HTTPException(status_code=404)
    return FileResponse(path)
