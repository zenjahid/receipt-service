"""The thank-you sentence: written by a model when one is set up, fixed otherwise.

Nothing here touches the network: the ``openai`` module is replaced with a
stub that records what the real client would have been asked. That is the
point of the design - the call is optional and its failure is a normal path.
"""

import sys
import types
from pathlib import Path
from types import SimpleNamespace

import pytest
from docx import Document
from fastapi.testclient import TestClient

from app import db, notes, services

BODY = {
    "donor_name": "Rahim Uddin",
    "email": "rahim@example.com",
    "tax_certificate_no": "TEC-2026-77",
    "donation_date": "2026-12-03",
    "payment_method": "bkash",
    "discount_percent": 0,
    "lines": [{"purpose": "Education fund", "amount": 500, "quantity": 2}],
}

SENTENCE = "Thank you, Rahim, for putting 1,000 taka into education for a young person."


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


@pytest.fixture
def no_key(monkeypatch):
    monkeypatch.delenv(notes.API_KEY_VAR, raising=False)
    monkeypatch.delenv(notes.BASE_URL_VAR, raising=False)
    monkeypatch.delenv(notes.MODEL_VAR, raising=False)


def install_fake_openai(monkeypatch, reply=SENTENCE, error=None):
    """Replace ``import openai`` with a stub; return what it was asked."""
    seen = {}

    class FakeCompletions:
        def create(self, **kwargs):
            seen["request"] = kwargs
            if error is not None:
                raise error
            return SimpleNamespace(
                choices=[SimpleNamespace(message=SimpleNamespace(content=reply))]
            )

    class FakeClient:
        def __init__(self, **kwargs):
            seen["client"] = kwargs
            self.chat = SimpleNamespace(completions=FakeCompletions())

    module = types.ModuleType("openai")
    module.OpenAI = FakeClient
    monkeypatch.setitem(sys.modules, "openai", module)
    return seen


def receipt_text(path):
    document = Document(str(path))
    return "\n".join(paragraph.text for paragraph in document.paragraphs)


def create(client):
    response = client.post("/receipts", json=BODY)
    assert response.status_code == 200, response.text
    return response.json()


# --- no key: the fixed sentence, and no call at all -----------------------


def test_without_a_key_the_receipt_carries_the_fixed_sentence(client, no_key, monkeypatch):
    seen = install_fake_openai(monkeypatch)

    body = create(client)

    assert body["thank_you_note"] == notes.FALLBACK
    assert seen == {}  # no client built, no request made
    assert notes.FALLBACK in receipt_text(services.OUTPUT_DIR / f"{body['receipt_no']}.docx")


def test_a_blank_key_is_the_same_as_no_key(client, monkeypatch):
    monkeypatch.setenv(notes.API_KEY_VAR, "   ")
    seen = install_fake_openai(monkeypatch)

    body = create(client)

    assert body["thank_you_note"] == notes.FALLBACK
    assert seen == {}


def test_the_fallback_sentence_does_not_depend_on_the_donation(no_key):
    assert notes.thank_you_note(BODY) == notes.FALLBACK
    other = dict(BODY, donor_name="Someone Else", lines=[{"purpose": "Water", "amount": 1, "quantity": 1}])
    assert notes.thank_you_note(other) == notes.FALLBACK


# --- with a key: the model's sentence ------------------------------------


def test_with_a_key_the_models_sentence_goes_on_the_receipt(client, monkeypatch):
    monkeypatch.setenv(notes.API_KEY_VAR, "test-key-123")
    install_fake_openai(monkeypatch)

    body = create(client)

    assert body["thank_you_note"] == SENTENCE
    assert SENTENCE in receipt_text(services.OUTPUT_DIR / f"{body['receipt_no']}.docx")


def test_the_key_is_read_from_the_environment(monkeypatch):
    monkeypatch.setenv(notes.API_KEY_VAR, "test-key-123")
    seen = install_fake_openai(monkeypatch)

    assert notes.thank_you_note(BODY) == SENTENCE
    assert seen["client"]["api_key"] == "test-key-123"


def test_the_default_endpoint_and_model(monkeypatch, no_key):
    monkeypatch.setenv(notes.API_KEY_VAR, "k")
    seen = install_fake_openai(monkeypatch)

    notes.thank_you_note(BODY)

    assert seen["client"]["base_url"] is None  # the library's own default
    assert seen["request"]["model"] == notes.DEFAULT_MODEL


def test_the_base_address_and_model_can_be_changed(monkeypatch, no_key):
    monkeypatch.setenv(notes.API_KEY_VAR, "k")
    monkeypatch.setenv(notes.BASE_URL_VAR, "http://localhost:11434/v1")
    monkeypatch.setenv(notes.MODEL_VAR, "llama3.1")
    seen = install_fake_openai(monkeypatch)

    notes.thank_you_note(BODY)

    assert seen["client"]["base_url"] == "http://localhost:11434/v1"
    assert seen["request"]["model"] == "llama3.1"


def test_the_prompt_carries_the_donation_and_not_the_private_details(monkeypatch, no_key):
    monkeypatch.setenv(notes.API_KEY_VAR, "k")
    seen = install_fake_openai(monkeypatch)

    notes.thank_you_note(BODY)

    system, user = seen["request"]["messages"]
    assert system["role"] == "system" and user["role"] == "user"
    assert "Rahim Uddin" in user["content"]
    assert "BDT 1,000.00" in user["content"]
    assert "Education fund" in user["content"]
    assert "rahim@example.com" not in user["content"]
    assert "TEC-2026-77" not in user["content"]


# --- every failure ends at the fixed sentence ----------------------------


@pytest.mark.parametrize("reply", [None, "", "   ", "\n\n"])
def test_an_empty_answer_falls_back(client, monkeypatch, reply):
    monkeypatch.setenv(notes.API_KEY_VAR, "k")
    install_fake_openai(monkeypatch, reply=reply)

    body = create(client)

    assert body["thank_you_note"] == notes.FALLBACK


def test_a_failing_request_still_creates_the_receipt(client, monkeypatch):
    monkeypatch.setenv(notes.API_KEY_VAR, "k")
    install_fake_openai(monkeypatch, error=RuntimeError("the endpoint is down"))

    body = create(client)

    assert body["thank_you_note"] == notes.FALLBACK
    assert (services.OUTPUT_DIR / f"{body['receipt_no']}.docx").is_file()
    assert db.get_receipt(body["receipt_no"])["status"] == "active"


def test_an_unreadable_answer_falls_back(monkeypatch, no_key):
    monkeypatch.setenv(notes.API_KEY_VAR, "k")

    class Odd:
        def __init__(self, **kwargs):
            self.chat = SimpleNamespace(
                completions=SimpleNamespace(
                    create=lambda **kw: SimpleNamespace(choices=[])
                )
            )

    module = types.ModuleType("openai")
    module.OpenAI = Odd
    monkeypatch.setitem(sys.modules, "openai", module)

    assert notes.thank_you_note(BODY) == notes.FALLBACK


def test_a_missing_package_falls_back(monkeypatch):
    monkeypatch.setenv(notes.API_KEY_VAR, "k")
    monkeypatch.setitem(sys.modules, "openai", None)  # makes the import fail

    assert notes.thank_you_note(BODY) == notes.FALLBACK


def test_a_donation_missing_a_field_falls_back(monkeypatch, no_key):
    # The prompt is built inside the guarded block, so a broken donation
    # cannot take the receipt down with it.
    monkeypatch.setenv(notes.API_KEY_VAR, "k")
    install_fake_openai(monkeypatch)

    assert notes.thank_you_note({"donor_name": "Rahim"}) == notes.FALLBACK


def test_the_note_is_never_empty(monkeypatch, no_key):
    assert notes.thank_you_note(BODY) == notes.FALLBACK
    assert notes.FALLBACK.strip()


# --- what the model wrote is tidied before it reaches the receipt --------


def test_quotes_and_newlines_are_removed(monkeypatch, no_key):
    monkeypatch.setenv(notes.API_KEY_VAR, "k")
    install_fake_openai(monkeypatch, reply='"Thank you,\n   Rahim."')

    assert notes.thank_you_note(BODY) == "Thank you, Rahim."


def test_a_long_answer_is_cut_at_a_word_boundary(monkeypatch, no_key):
    monkeypatch.setenv(notes.API_KEY_VAR, "k")
    install_fake_openai(monkeypatch, reply="Thank you " * 200)

    note = notes.thank_you_note(BODY)

    assert len(note) <= notes.MAX_LENGTH
    assert note.endswith(".")
    assert "  " not in note