import copy

from app.services import build_context

BASIC = {
    "donor_name": "Rahim Uddin",
    "email": None,
    "donation_date": "2026-12-03",
    "payment_method": "bkash",
    "discount_percent": 0,
    "notes": None,
    "lines": [
        {"purpose": "Student sponsorship", "amount": 1500, "quantity": 2},
        {"purpose": "Book fund", "amount": 315, "quantity": 1},
    ],
}


def test_context_values():
    ctx = build_context(copy.deepcopy(BASIC), "YASS-R-1")
    assert ctx["payable_display"] == "3,315.00"
    assert ctx["payable_words"] == "Taka Three Thousand Three Hundred Fifteen Only"
    assert ctx["donation_date"] == "03/12/2026"
    assert ctx["lines"][0]["line_total"] == "3,000.00"


def test_receipt_without_notes_does_not_crash():
    data = copy.deepcopy(BASIC)
    data["donor_name"] = "No Notes Donor"
    ctx = build_context(data, "YASS-R-2")
    assert not ctx["notes"]


def test_second_receipt_for_same_donor_shows_the_new_donation():
    # Reported by a donor: "My second receipt showed the amount of my first donation."
    build_context(copy.deepcopy(BASIC), "YASS-R-3")
    second = copy.deepcopy(BASIC)
    second["lines"] = [{"purpose": "Winter clothes", "amount": 800, "quantity": 1}]
    ctx = build_context(second, "YASS-R-4")
    assert ctx["payable_display"] == "800.00"
    assert ctx["receipt_no"] == "YASS-R-4"
