import calendar
import re
from dataclasses import dataclass
from datetime import date

from .errors import InvoiceError

MONTH_NAMES = (
    "Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio",
    "Julio", "Agosto", "Septiembre", "Octubre", "Noviembre", "Diciembre",
)

_PERIOD = re.compile(r"(\d{4})-(\d{2})")


@dataclass(frozen=True, order=True)
class BillingPeriod:
    year: int
    month: int

    def __post_init__(self):
        if not (isinstance(self.year, int) and 1 <= self.year <= 9999):
            raise InvoiceError(f"Invalid year: {self.year!r}")
        if not (isinstance(self.month, int) and 1 <= self.month <= 12):
            raise InvoiceError(f"Invalid month: {self.month!r}")

    @classmethod
    def parse(cls, text: str) -> "BillingPeriod":
        match = _PERIOD.fullmatch(text.strip()) if isinstance(text, str) else None
        if not match:
            raise InvoiceError(f"Invalid period {text!r}: expected YYYY-MM")
        return cls(int(match[1]), int(match[2]))

    @classmethod
    def from_date(cls, day: date) -> "BillingPeriod":
        return cls(day.year, day.month)

    @property
    def start(self) -> date:
        return date(self.year, self.month, 1)

    @property
    def end(self) -> date:
        return date(self.year, self.month, calendar.monthrange(self.year, self.month)[1])

    @property
    def month_name(self) -> str:
        return MONTH_NAMES[self.month - 1]

    @property
    def months_since_year_zero(self) -> int:
        return self.year * 12 + self.month - 1

    def range_text(self) -> str:
        """Period as printed on the invoice: 01-11-2026 / 30-11-2026."""
        return f"{self.start:%d-%m-%Y} / {self.end:%d-%m-%Y}"

    def __str__(self) -> str:
        return f"{self.year:04d}-{self.month:02d}"
