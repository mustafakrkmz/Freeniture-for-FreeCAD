import pytest

from mobilya.services.numbers import parse_amount


@pytest.mark.parametrize("text, value", [
    ("1250", 1250), ("1.250", 1250), ("12.500", 12500), ("1.250.000", 1250000), ("1.250,50", 1250.5),
    ("2.450,50", 2450.5), ("1,250.50", 1250.5), ("1,250,000", 1250000), ("2,5", 2.5), ("2.5", 2.5),
    ("0.125", 0.125), ("0,125", 0.125), ("1 250", 1250), ("350 TL", 350), ("₺1.200", 1200), ("", 0), ("12,50", 12.5),
])
def test_amounts_typed_the_turkish_or_english_way(text, value):
    assert parse_amount(text) == pytest.approx(value)


@pytest.mark.parametrize("text", ["-5", "abc", "1..2", "inf", "nan"])
def test_nonsense_and_negative_are_refused(text):
    with pytest.raises(ValueError):
        parse_amount(text)
