from volheat.formatting import inr_group, lakh, pct


def test_inr_group_spec_cases():
    assert inr_group(999) == "999"
    assert inr_group(1000) == "1,000"
    assert inr_group(99999) == "99,999"
    assert inr_group(100000) == "1,00,000"
    assert inr_group(2807228) == "28,07,228"
    assert inr_group(222467) == "2,22,467"


def test_inr_group_negative_and_decimals():
    assert inr_group(-222467) == "-2,22,467"
    assert inr_group(1234567.891, dp=2) == "12,34,567.89"
    assert inr_group(0) == "0"


def test_lakh_and_pct():
    assert lakh(222467) == "2.22 lakh"
    assert pct(0.52) == "52.0%"
