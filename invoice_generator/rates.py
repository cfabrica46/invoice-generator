from dataclasses import dataclass
from decimal import Decimal

from .billing import BillingPeriod
from .errors import InvoiceError


@dataclass(frozen=True)
class ServiceRate:
    effective_from: BillingPeriod
    amount: Decimal


def validate_rates(rates) -> tuple[ServiceRate, ...]:
    """Return rates sorted by effective period; reject empty or duplicate sets."""
    ordered = tuple(sorted(rates, key=lambda r: r.effective_from))
    if not ordered:
        raise InvoiceError("At least one service rate is required")
    periods = [r.effective_from for r in ordered]
    if len(set(periods)) != len(periods):
        raise InvoiceError("Duplicate service rate effective period")
    return ordered


def rate_for(rates: tuple[ServiceRate, ...], period: BillingPeriod) -> Decimal:
    """Amount of the latest rate whose effective period is not after `period`."""
    applicable = [r for r in rates if r.effective_from <= period]
    if not applicable:
        raise InvoiceError(
            f"No service rate configured for {period}; "
            f"earliest rate starts at {rates[0].effective_from}. "
            "Add a rate or pass --amount."
        )
    return applicable[-1].amount
