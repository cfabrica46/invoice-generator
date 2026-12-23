import pytest

from invoice_generator.billing import BillingPeriod
from invoice_generator.errors import InvoiceError
from invoice_generator.output import ensure_writable, output_path


def test_output_path_uses_period_year_and_month_name(config):
    assert str(output_path(config, BillingPeriod(2026, 11))) == "output/2026/TestPersonNoviembre.pdf"
    assert str(output_path(config, BillingPeriod(2026, 9))) == "output/2026/TestPersonSeptiembre.pdf"
    assert str(output_path(config, BillingPeriod(2027, 1))) == "output/2027/TestPersonEnero.pdf"


def test_existing_file_is_never_silently_overwritten(tmp_path):
    target = tmp_path / "a.pdf"
    ensure_writable(target, force=False)
    target.write_bytes(b"x")
    with pytest.raises(InvoiceError, match="--force"):
        ensure_writable(target, force=False)
    ensure_writable(target, force=True)
