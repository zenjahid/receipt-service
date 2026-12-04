from app.utils import amount_in_words, apply_discount, calculate_subtotal, format_money, parse_date


def test_subtotal_uses_quantity():
    lines = [{"amount": 1500, "quantity": 2}, {"amount": 315, "quantity": 1}]
    assert calculate_subtotal(lines) == 3315


def test_discount_reduces_the_amount():
    assert apply_discount(3750, 10) == 3375
    assert apply_discount(3750, 0) == 3750


def test_money_rounds_half_up_like_an_accountant():
    # Finance team: 2.675 must become 2.68 and 1002.675 must become 1002.68
    assert apply_discount(2.675, 0) == 2.68
    assert apply_discount(1002.675, 0) == 1002.68


def test_format_money():
    assert format_money(1500.5) == "1,500.50"


def test_parse_date_for_any_day_of_month():
    assert parse_date("2026-12-03") == "03/12/2026"
    assert parse_date("2026-11-25") == "25/11/2026"


def test_amount_in_words():
    assert amount_in_words(1050) == "Taka One Thousand Fifty Only"
    assert amount_in_words(1015) == "Taka One Thousand Fifteen Only"
    assert amount_in_words(12) == "Taka Twelve Only"
    assert amount_in_words(3315) == "Taka Three Thousand Three Hundred Fifteen Only"
