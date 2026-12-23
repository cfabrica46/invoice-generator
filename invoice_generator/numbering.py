from dataclasses import dataclass

from .billing import BillingPeriod
from .errors import InvoiceError


@dataclass(frozen=True)
class NumberReference:
    period: BillingPeriod
    number: int


def invoice_number(reference: NumberReference, period: BillingPeriod) -> int:
    """Sequence grows by one per calendar month from the reference invoice."""
    number = reference.number + (
        period.months_since_year_zero - reference.period.months_since_year_zero
    )
    if number < 1:
        raise InvoiceError(
            f"Calculated invoice number for {period} is {number}; "
            "use --invoice-number to set it explicitly"
        )
    return number


def format_invoice_id(prefix: str, number: int) -> str:
    return f"{prefix}-{number}"
