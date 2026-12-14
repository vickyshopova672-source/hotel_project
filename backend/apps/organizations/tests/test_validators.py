import pytest

from apps.organizations.validators import (
    compact,
    is_valid_bic,
    is_valid_eik,
    is_valid_iban,
    is_valid_vat_number,
)


@pytest.mark.parametrize("value", ["123456786", "100000001", "000000000"])
def test_valid_eik(value):
    assert is_valid_eik(value)


def test_eik_fallback_weights():
    # 5 * 2 = 10 (mod 11), so the second set of weights decides: 5 * 4 = 20 = 9 (mod 11).
    assert is_valid_eik("050000009")
    assert not is_valid_eik("050000000")


def test_branch_eik():
    # 6*2 + 0*7 + 0*3 + 1*5 = 17 = 6 (mod 11)
    assert is_valid_eik("1234567860016")
    assert not is_valid_eik("1234567860017")


@pytest.mark.parametrize("value", ["", "123456789", "12345678", "12345678a", "1234567860"])
def test_invalid_eik(value):
    assert not is_valid_eik(value)


def test_iban():
    assert is_valid_iban(compact("BG80 BNBG 9661 1020 3456 78"))  # the official example
    assert is_valid_iban("DE89370400440532013000")
    assert not is_valid_iban("BG81BNBG96611020345678")
    assert not is_valid_iban("BG80BNBG966110203456")


def test_vat_and_bic():
    assert is_valid_vat_number("BG123456786")
    assert not is_valid_vat_number("BG12345678")
    assert not is_valid_vat_number("123456786")
    assert is_valid_bic("BNBGBGSD") and is_valid_bic("BNBGBGSDXXX")
    assert not is_valid_bic("BNBG")
