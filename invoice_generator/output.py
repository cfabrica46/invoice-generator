from os.path import lexists
from pathlib import Path

from .billing import BillingPeriod
from .config import Config
from .errors import InvoiceError


def output_path(config: Config, period: BillingPeriod) -> Path:
    return config.output_dir / str(period.year) / f"{config.output_label}{period.month_name}.pdf"


def ensure_writable(path: Path, force: bool) -> None:
    if not force and lexists(path):
        raise InvoiceError(f"Output file already exists: {path}. Use --force to overwrite it.")
