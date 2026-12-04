from typing import List, Optional

from pydantic import BaseModel


class Line(BaseModel):
    purpose: str
    amount: float
    quantity: int = 1


class ReceiptRequest(BaseModel):
    donor_name: str
    email: Optional[str] = None
    tax_certificate_no: Optional[str] = None
    donation_date: str  # ISO format: YYYY-MM-DD
    payment_method: str  # cash, bkash or bank
    discount_percent: float = 0
    notes: Optional[str] = None
    lines: List[Line]
