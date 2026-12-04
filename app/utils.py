"""Money, date and wording helpers for donation receipts."""

from datetime import datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

ONES = ["", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine"]
TEENS = ["Ten", "Eleven", "Twelve", "Thirteen", "Fourteen", "Fifteen", "Sixteen", "Seventeen", "Eighteen", "Nineteen"]
TENS = ["", "", "Twenty", "Thirty", "Forty", "Fifty", "Sixty", "Seventy", "Eighty", "Ninety"]


def line_total(line):
    """Total for one receipt line (amount x quantity)."""
    return line["amount"] * line["quantity"]


def calculate_subtotal(lines):
    return sum(line_total(l) for l in lines)


def _round_money(amount):
    """Round to 2 decimals the way an accountant does: half up, not half to even."""
    return Decimal(str(amount)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def apply_discount(subtotal, discount_percent):
    """Return the amount payable after the discount, rounded to 2 decimals."""
    if not discount_percent:
        return float(_round_money(subtotal))
    payable = Decimal(str(subtotal)) * (1 - Decimal(str(discount_percent)) / 100)
    return float(_round_money(payable))


def round_money(amount):
    """Round a money amount to 2 decimals, half up, as a float."""
    return float(_round_money(amount))


def format_money(amount):
    """1500.5 -> '1,500.50'"""
    return f"{_round_money(amount):,.2f}"


def parse_date(date_string):
    """Convert an ISO date 'YYYY-MM-DD' to 'DD/MM/YYYY'."""
    d = datetime.strptime(date_string, "%Y-%m-%d")
    return d.strftime("%d/%m/%Y")


def _below_thousand(n):
    words = []
    if n >= 100:
        words.append(ONES[n // 100] + " Hundred")
        n %= 100
    if n >= 20:
        words.append(TENS[n // 10])
        n %= 10
    elif n >= 10:
        words.append(TEENS[n - 10])
        n = 0
    if n > 0:
        words.append(ONES[n])
    return " ".join(w for w in words if w)


_SCALES = ["", " Thousand", " Million", " Billion", " Trillion"]


def amount_in_words(amount):
    """1050 -> 'Taka One Thousand Fifty Only'; 1015.5 -> '... Fifteen and Fifty Paisa Only'."""
    try:
        value = _round_money(amount)
    except InvalidOperation:
        raise ValueError("amount is too large")
    if value < 0:
        raise ValueError("amount cannot be negative")

    taka = int(value)
    paisa = int((value - taka) * 100)
    if taka == 0 and paisa == 0:
        return "Taka Zero Only"

    parts = []
    n = taka
    scale = 0
    while n:
        group = n % 1000
        if group:
            if scale >= len(_SCALES):
                raise ValueError("amount is too large")
            parts.insert(0, _below_thousand(group) + _SCALES[scale])
        n //= 1000
        scale += 1

    words = "Taka " + " ".join(parts) if parts else "Taka Zero"
    if paisa:
        words += " and " + _below_thousand(paisa) + " Paisa"
    return words + " Only"
