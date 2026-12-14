"""Bulgarian personal numbers. All functions expect values without spaces."""

import re
from datetime import date

EGN_WEIGHTS = (2, 4, 8, 5, 10, 9, 7, 3, 6)
LNCH_WEIGHTS = (21, 19, 17, 13, 11, 9, 7, 3, 1)


def _checksum(value: str, weights: tuple[int, ...]) -> int:
    return sum(int(digit) * weight for digit, weight in zip(value, weights, strict=False))


def egn_birth_date(value: str) -> date | None:
    """Two digits each for year, month and day; the month also says in which century."""
    year, month, day = int(value[:2]), int(value[2:4]), int(value[4:6])
    century, month = {0: (1900, month), 1: (1800, month - 20), 2: (2000, month - 40)}.get(
        month // 20, (1900, 0)
    )
    try:
        return date(century + year, month, day)
    except ValueError:
        return None


def is_valid_egn(value: str) -> bool:
    if not re.fullmatch(r"[0-9]{10}", value) or egn_birth_date(value) is None:
        return False
    return _checksum(value, EGN_WEIGHTS) % 11 % 10 == int(value[9])


def egn_is_male(value: str) -> bool:
    return int(value[8]) % 2 == 0


def is_valid_lnch(value: str) -> bool:
    """Personal number of a foreigner."""
    return bool(re.fullmatch(r"[0-9]{10}", value)) and _checksum(value, LNCH_WEIGHTS) % 10 == int(value[9])
