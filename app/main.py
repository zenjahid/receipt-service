from fastapi import FastAPI
from fastapi.responses import FileResponse

from app import db
from app.models import ReceiptRequest
from app.services import OUTPUT_DIR, build_context, render_receipt

app = FastAPI(title="Donation Receipt Service")

db.init_db()


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/receipts")
def create_receipt(request: ReceiptRequest):
    data = request.model_dump()
    receipt_no = db.next_receipt_number()
    ctx = build_context(data, receipt_no)
    path = render_receipt(ctx)
    db.save_receipt(receipt_no, ctx["donor_name"], ctx["payment_method"], ctx["payable"], str(path))
    return {"receipt_no": receipt_no, "payable": ctx["payable_display"], "file": str(path)}


@app.get("/receipts")
def receipts():
    return db.list_receipts()


@app.get("/files")
def get_file(name: str):
    """Download a generated receipt by its file name, e.g. /files?name=YASS-R-12.docx"""
    return FileResponse(OUTPUT_DIR / name)
