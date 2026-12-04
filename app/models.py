import re
from datetime import date, datetime
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
PAYMENT_METHODS = {"cash", "bkash", "bank"}

# amount_in_words() can name groups up to trillions, so the payable must stay
# below 10^15; anything larger could not be written on the receipt.
MAX_TOTAL = 10 ** 15
MIN_DATE = date(1900, 1, 1)


def parse_iso_date(value, field):
    """Return the ``date`` for a YYYY-MM-DD string, or raise ValueError.

    Shared by the request model and the report endpoint, so both reject the
    same input with the same message.
    """
    if not isinstance(value, str) or not DATE_RE.fullmatch(value):
        raise ValueError(f"{field} must be YYYY-MM-DD")
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError as exc:
        raise ValueError(f"{field} must be a real date") from exc


class Line(BaseModel):
    purpose: str
    amount: float = Field(gt=0, le=1_000_000_000)
    quantity: int = Field(ge=1, le=1_000_000)

    @field_validator("purpose")
    @classmethod
    def _purpose_not_blank(cls, value):
        value = value.strip()
        if not value:
            raise ValueError("purpose cannot be blank")
        return value


class ReceiptRequest(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)

    donor_name: str
    email: Optional[str] = None
    tax_certificate_no: Optional[str] = None
    donation_date: str  # strict YYYY-MM-DD, not in the future
    payment_method: str  # cash, bkash or bank
    discount_percent: float = Field(default=0, ge=0, le=50)
    notes: Optional[str] = None
    pdf: bool = False  # also write a PDF next to the Word receipt
    lines: List[Line] = Field(min_length=1)

    @field_validator("donor_name")
    @classmethod
    def _donor_name_not_blank(cls, value):
        value = value.strip()
        if not value:
            raise ValueError("donor_name cannot be blank")
        return value

    @field_validator("email")
    @classmethod
    def _email_looks_like_an_email(cls, value):
        if value is None:
            return None
        value = value.strip()
        if not value:
            return None
        if not EMAIL_RE.fullmatch(value):
            raise ValueError("email must look like name@example.com")
        return value

    @field_validator("tax_certificate_no")
    @classmethod
    def _blank_tax_number_means_none(cls, value):
        if value is None:
            return None
        value = value.strip()
        return value or None

    @field_validator("donation_date")
    @classmethod
    def _real_date_not_in_the_future(cls, value):
        parsed = parse_iso_date(value, "donation_date")
        if parsed > date.today():
            raise ValueError("donation_date cannot be in the future")
        if parsed < MIN_DATE:
            raise ValueError("donation_date is too far in the past")
        return value

    @field_validator("payment_method")
    @classmethod
    def _known_payment_method(cls, value):
        value = value.strip().lower()
        if value not in PAYMENT_METHODS:
            raise ValueError("payment_method must be one of: cash, bkash, bank")
        return value

    @field_validator("notes")
    @classmethod
    def _strip_notes(cls, value):
        return value.strip() if value else value

    @model_validator(mode="after")
    def _total_can_be_written_out(self):
        total = sum(line.amount * line.quantity for line in self.lines)
        if total >= MAX_TOTAL:
            raise ValueError("total amount is too large to write out")
        return self


class VoidRequest(BaseModel):
    reason: str

    @field_validator("reason")
    @classmethod
    def _reason_not_blank(cls, value):
        value = value.strip()
        if not value:
            raise ValueError("reason cannot be blank")
        return value