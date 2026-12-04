"""A short thank-you line for a receipt, written by an LLM when one is set up.

The note is a courtesy on top of the receipt, never part of it, so nothing in
this module is allowed to raise: a receipt must be written whether or not a
model is reachable. No key, no ``openai`` package, no network, a timeout, an
error, a refusal, or an answer that makes no sense all end at the same fixed
sentence, and the receipt is created just the same.

The key is read from the environment at the moment of use, so no secret is
ever read from - or written into - this repository. The endpoint is the
OpenAI-compatible chat API, which is what most providers offer: the default
is OpenAI itself, and ``OPENAI_BASE_URL`` points the same code at a local
model or at another provider's compatible endpoint. See ``.env.example``.
"""

import logging
import os

from app.utils import (
    apply_discount,
    calculate_subtotal,
    format_money,
    line_total,
)

logger = logging.getLogger(__name__)

API_KEY_VAR = "OPENAI_API_KEY"
BASE_URL_VAR = "OPENAI_BASE_URL"
MODEL_VAR = "OPENAI_MODEL"
DEFAULT_MODEL = "gpt-4o-mini"

TIMEOUT = 10.0  # seconds; a receipt should never wait long on a model
MAX_TOKENS = 120
MAX_LENGTH = 240  # characters of the note that fit on the receipt

# Printed on every receipt when no model wrote one. Keep it true for any gift.
FALLBACK = (
    "Thank you for your generous donation to YASONTEC. "
    "Your support helps young people build a better future."
)

SYSTEM = (
    "You write the closing line of a donation receipt for YASONTEC, a society "
    "that supports young people. Reply with one warm, personal thank-you "
    "sentence addressed to the donor named in the donation details, in the "
    "second person, under 30 words. No greeting, no sign-off, no quotation "
    "marks, no emoji, plain text only."
)

try:  # Optional: lets a local .env file work without extra ceremony.
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:
    pass


def _prompt(data):
    """What the model is told about the donation.

    The donor's email and tax certificate number are left out on purpose:
    a thank-you does not need them, and they are the only personal details
    here that are not already on the face of the receipt.
    """
    gifts = "; ".join(
        f"{line['purpose']} for BDT {format_money(line_total(line))}"
        for line in data["lines"]
    )
    payable = apply_discount(calculate_subtotal(data["lines"]), data.get("discount_percent"))
    return (
        f"Donor: {data['donor_name'].strip()}\n"
        f"Amount given: BDT {format_money(payable)}\n"
        f"Given for: {gifts}\n"
        f"Payment method: {data['payment_method']}\n"
        f"Donation date: {data['donation_date']}"
    )


def _clean(reply):
    """The model's sentence as it can go on a receipt, or None if it is empty.

    Models like to wrap their answer in quotes and to add a newline; neither
    belongs on a receipt line. A long answer is cut at a word boundary so the
    paragraph cannot run away with the page.
    """
    if not isinstance(reply, str):
        return None
    text = " ".join(reply.split()).strip().strip('"').strip("'").strip()
    if len(text) > MAX_LENGTH:
        cut = text[:MAX_LENGTH].rsplit(" ", 1)[0].rstrip(" ,;:")
        text = cut if cut.endswith((".", "!", "?")) else f"{cut}."
    return text or None


def _from_model(data, api_key):
    """Ask the endpoint for a sentence, or return None at the first problem.

    Every failure has the same outcome - the fixed sentence - so the
    difference between a retryable and a permanent error buys nothing here,
    and none of them is worth failing the receipt over. The import is inside
    the function so the service starts without the package installed.
    """
    try:
        from openai import OpenAI

        client = OpenAI(
            api_key=api_key,
            base_url=os.environ.get(BASE_URL_VAR) or None,
            timeout=TIMEOUT,
            max_retries=1,  # one quick retry; the fallback sentence is waiting
        )
        completion = client.chat.completions.create(
            model=os.environ.get(MODEL_VAR) or DEFAULT_MODEL,
            max_tokens=MAX_TOKENS,
            messages=[
                {"role": "system", "content": SYSTEM},
                {"role": "user", "content": _prompt(data)},
            ],
        )
        return _clean(completion.choices[0].message.content)
    except Exception as exc:  # see the docstring: the fallback is the answer
        logger.warning("thank-you note: using the fallback sentence (%s)", exc)
        return None


def thank_you_note(data):
    """A thank-you sentence for this donation. Never raises, never empty."""
    api_key = (os.environ.get(API_KEY_VAR) or "").strip()
    if api_key:
        note = _from_model(data, api_key)
        if note:
            return note
    return FALLBACK