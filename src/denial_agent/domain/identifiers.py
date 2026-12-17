"""Business identifier formats. Single source of truth for API validation and generators."""

import re
from typing import Final

CLAIM_NUMBER_RE: Final = re.compile(r"^CLM-\d{10}$")
PAYER_CODE_RE: Final = re.compile(r"^PYR-[A-Z]{3}$")
TENANT_CODE_RE: Final = re.compile(r"^TEN-[A-Z]{3}$")
POLICY_CODE_RE: Final = re.compile(r"^POL-[A-Z]{3}-[A-Z]{2,4}-\d{3}$")
AUTH_NUMBER_RE: Final = re.compile(r"^AUTH-[A-Z]{3}-\d{8}$")
CARC_RE: Final = re.compile(r"^[A-Z]?\d{1,3}$")

# Path-parameter patterns (FastAPI `pattern=`) mirror the regexes above.
CLAIM_NUMBER_PATTERN: Final = CLAIM_NUMBER_RE.pattern
PAYER_CODE_PATTERN: Final = PAYER_CODE_RE.pattern


def claim_number(sequence: int) -> str:
    return f"CLM-{sequence:010d}"


def is_claim_number(value: str) -> bool:
    return CLAIM_NUMBER_RE.fullmatch(value) is not None


def npi_check_digit(first_nine: str) -> int:
    """Luhn check digit for an NPI, computed with the 80840 prefix (standard NPI rule)."""
    digits = [int(d) for d in "80840" + first_nine]
    total = 0
    for index, digit in enumerate(reversed(digits)):
        value = digit * 2 if index % 2 == 0 else digit
        total += value - 9 if value > 9 else value
    return (10 - total % 10) % 10


def synthetic_npi(nine_digits: str) -> str:
    """Build a Luhn-valid NPI. Synthetic NPIs start with 9, a range not issued to real providers."""
    if len(nine_digits) != 9 or not nine_digits.isdigit() or nine_digits[0] != "9":
        raise ValueError("synthetic NPI base must be 9 digits starting with '9'")
    return nine_digits + str(npi_check_digit(nine_digits))


def is_valid_npi(npi: str) -> bool:
    return len(npi) == 10 and npi.isdigit() and npi_check_digit(npi[:9]) == int(npi[9])
