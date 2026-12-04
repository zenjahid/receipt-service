"""The /files endpoint must only serve files from the output folder."""

import tempfile
from pathlib import Path

from fastapi.testclient import TestClient

from app import db
from app.services import OUTPUT_DIR

# Point the database at a temporary file before app.main runs init_db().
_TMP = Path(tempfile.mkdtemp())
db.DB_PATH = _TMP / "test.db"

from app.main import app  # noqa: E402  (import after DB_PATH is set)

client = TestClient(app)


def test_files_rejects_files_outside_output():
    attempts = [
        "../README.md",
        "..\\README.md",
        "../../etc/passwd",
        "/etc/passwd",
        "C:/Windows/win.ini",
        "subdir/YASS-R-1.docx",
    ]
    for name in attempts:
        response = client.get("/files", params={"name": name})
        assert response.status_code == 404, f"{name} was served"


def test_files_serves_a_receipt_in_output():
    receipt = OUTPUT_DIR / "pytest-check.docx"
    receipt.write_bytes(b"receipt bytes")
    try:
        response = client.get("/files", params={"name": receipt.name})
        assert response.status_code == 200
        assert response.content == b"receipt bytes"
    finally:
        receipt.unlink()


def test_files_returns_404_for_a_missing_file():
    response = client.get("/files", params={"name": "does-not-exist.docx"})
    assert response.status_code == 404


def test_files_returns_404_for_an_empty_name():
    response = client.get("/files", params={"name": ""})
    assert response.status_code == 404