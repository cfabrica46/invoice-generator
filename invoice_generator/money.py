import re
from decimal import Decimal

from .errors import InvoiceError

_WHOLE_NUMBER = re.compile(r"\d+")


def parse_amount(value: object, label: str = "amount") -> Decimal:
    """Parse a positive whole-USD amount from an int or a plain digit string.

    Separators are rejected on purpose: "1.925" is ambiguous between Spanish
    thousands and a decimal point.
    """
    if isinstance(value, bool):
        raise InvoiceError(f"Invalid {label}: {value!r}")
    if isinstance(value, int):
        text = str(value)
    elif isinstance(value, str):
        text = value.strip()
    else:
        raise InvoiceError(f"Invalid {label}: {value!r}")
    if not _WHOLE_NUMBER.fullmatch(text):
        raise InvoiceError(
            f"Invalid {label} {value!r}: use whole digits only, without separators or cents"
        )
    amount = Decimal(text)
    if amount <= 0:
        raise InvoiceError(f"Invalid {label} {value!r}: must be greater than zero")
    return amount


def format_amount(amount: Decimal) -> str:
    """Spanish format with dot thousands separator and no cents: 1.925."""
    if amount != amount.to_integral_value():
        raise InvoiceError(f"Amount has cents, which are not supported: {amount}")
    return f"{int(amount):,}".replace(",", ".")
