from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from .billing import BillingPeriod
from .config import Config
from .errors import InvoiceError
from .money import parse_amount
from .numbering import format_invoice_id, invoice_number
from .rates import rate_for

SERVICE_NAME = "Servicios Profesionales"
MAX_ITEMS = 5
MAX_DESCRIPTION_LENGTH = 60


@dataclass(frozen=True)
class Item:
    description: str
    amount: Decimal


@dataclass(frozen=True)
class Invoice:
    invoice_id: str
    issue_date: date
    period: BillingPeriod
    service_description: str
    service_amount: Decimal
    items: tuple[Item, ...]

    @property
    def total(self) -> Decimal:
        return self.service_amount + sum((i.amount for i in self.items), Decimal(0))


def make_item(description: str, amount: object) -> Item:
    description = description.strip() if isinstance(description, str) else ""
    if not description:
        raise InvoiceError("Additional item description cannot be empty")
    if len(description) > MAX_DESCRIPTION_LENGTH:
        raise InvoiceError(
            f"Item description is longer than {MAX_DESCRIPTION_LENGTH} characters: {description!r}"
        )
    return Item(description, parse_amount(amount, f"amount of item {description!r}"))


def build_invoice(
    config: Config,
    period: BillingPeriod,
    issue_date: date,
    *,
    service_amount: object = None,
    invoice_number_override: int | None = None,
    items: tuple[Item, ...] = (),
) -> Invoice:
    if len(items) > MAX_ITEMS:
        raise InvoiceError(f"At most {MAX_ITEMS} additional items are allowed, got {len(items)}")

    if invoice_number_override is not None:
        number = invoice_number_override
        if isinstance(number, bool) or not isinstance(number, int) or number < 1:
            raise InvoiceError("Invoice number must be a positive integer")
    else:
        number = invoice_number(config.number_reference, period)

    if service_amount is None:
        amount = rate_for(config.rates, period)
    else:
        amount = parse_amount(service_amount, "service amount")

    return Invoice(
        invoice_id=format_invoice_id(config.invoice_prefix, number),
        issue_date=issue_date,
        period=period,
        service_description=f"{SERVICE_NAME} ({period.range_text()})",
        service_amount=amount,
        items=tuple(items),
    )
