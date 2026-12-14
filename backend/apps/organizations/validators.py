"""Formats of official identifiers. All functions expect normalized values."""

import re

IBAN_LENGTH_BG = 22


def compact(value: str) -> str:
    """Upper case without spaces: how identifiers are stored."""
    return re.sub(r"\s+", "", value or "").upper()


def _eik_check_digit(digits: list[int], weights: list[int], fallback: list[int]) -> int:
    remainder = sum(d * w for d, w in zip(digits, weights, strict=True)) % 11
    if remainder == 10:
        remainder = sum(d * w for d, w in zip(digits, fallback, strict=True)) % 11
    return remainder % 10


def is_valid_eik(value: str) -> bool:
    """Bulgarian company number (ЕИК/БУЛСТАТ): 9 digits, or 13 for a branch."""
    if not re.fullmatch(r"[0-9]{9}([0-9]{4})?", value):
        return False
    digits = [int(c) for c in value]
    if digits[8] != _eik_check_digit(digits[:8], list(range(1, 9)), list(range(3, 11))):
        return False
    return len(digits) == 9 or digits[12] == _eik_check_digit(digits[8:12], [2, 7, 3, 5], [4, 9, 5, 7])


def is_valid_vat_number(value: str) -> bool:
    """EU VAT number: country prefix + national part (Bulgaria: 9 or 10 digits)."""
    if value.startswith("BG"):
        return bool(re.fullmatch(r"BG[0-9]{9,10}", value))
    return bool(re.fullmatch(r"[A-Z]{2}[0-9A-Z+*]{2,12}", value))


def is_valid_iban(value: str) -> bool:
    if not re.fullmatch(r"[A-Z]{2}[0-9]{2}[0-9A-Z]{11,30}", value):
        return False
    if value.startswith("BG") and len(value) != IBAN_LENGTH_BG:
        return False
    rearranged = value[4:] + value[:4]
    return int("".join(str(int(c, 36)) for c in rearranged)) % 97 == 1


def is_valid_bic(value: str) -> bool:
    return bool(re.fullmatch(r"[A-Z]{6}[0-9A-Z]{2}([0-9A-Z]{3})?", value))
