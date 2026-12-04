"""Amounts above thousands and amounts with paisa must also be written out."""

import pytest

from app.utils import amount_in_words


def test_millions_do_not_crash():
    assert amount_in_words(1_000_000) == "Taka One Million Only"
    assert amount_in_words(2_500_000) == "Taka Two Million Five Hundred Thousand Only"
    assert (
        amount_in_words(1_234_567)
        == "Taka One Million Two Hundred Thirty Four Thousand Five Hundred Sixty Seven Only"
    )


def test_paisa_are_written_out():
    assert amount_in_words(1015.5) == "Taka One Thousand Fifteen and Fifty Paisa Only"
    assert amount_in_words(999.99) == "Taka Nine Hundred Ninety Nine and Ninety Nine Paisa Only"


def test_whole_amounts_keep_the_old_wording():
    assert amount_in_words(0) == "Taka Zero Only"
    assert amount_in_words(12) == "Taka Twelve Only"
    assert amount_in_words(1050) == "Taka One Thousand Fifty Only"


def test_negative_amount_is_rejected():
    with pytest.raises(ValueError):
        amount_in_words(-550)


def test_absurdly_large_amount_is_rejected():
    with pytest.raises(ValueError):
        amount_in_words(10 ** 18)