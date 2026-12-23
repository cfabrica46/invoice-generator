from datetime import date
from pathlib import Path

import pytest

from invoice_generator.cli import main, parse_date, parse_item
from invoice_generator.errors import InvoiceError

EXAMPLE = str(Path(__file__).parent.parent / "config.example.toml")
TODAY = date(2026, 11, 30)


def run(capsys, *args, today=TODAY):
    code = main(["--config", EXAMPLE, "--dry-run", *args], today=today)
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def test_defaults_to_current_month_and_today(capsys):
    code, out, _ = run(capsys)
    assert code == 0
    assert "TEST-25" in out and "30/11/2026" in out
    assert "01-11-2026 / 30-11-2026)  1.925" in out
    assert "Monto a Pagar: 1.925" in out
    assert "2026/TestPersonNoviembre.pdf" in out


def test_historical_period_uses_historical_rate_and_number(capsys):
    code, out, _ = run(capsys, "--period", "2026-10", "--date", "28/10/2026")
    assert code == 0
    assert "TEST-24" in out and "Monto a Pagar: 1.800" in out


def test_overrides_and_items(capsys):
    code, out, _ = run(
        capsys, "--amount", "3000", "--invoice-number", "100",
        "--item", "Bono Vacaciones=125", "--item", "Bono = Extra=1000",
    )
    assert code == 0
    assert "TEST-100" in out and "Monto a Pagar: 4.125" in out
    assert "Bono = Extra" in out


def test_errors_return_code_2_without_traceback(capsys):
    code, out, err = run(capsys, "--amount", "-5")
    assert code == 2 and out == "" and err.startswith("Error:")


def test_too_many_items_rejected(capsys):
    args = [a for i in range(6) for a in ("--item", f"Item {i}=10")]
    code, _, err = run(capsys, *args)
    assert code == 2 and "At most 5" in err


def test_existing_output_blocks_unless_forced(tmp_path, capsys):
    config = Path(EXAMPLE).read_text().replace('output_dir = "output"', 'output_dir = "out"')
    (tmp_path / "config.toml").write_text(config)
    (tmp_path / "out").mkdir()
    (tmp_path / "out" / "2026").mkdir()
    (tmp_path / "out" / "2026" / "TestPersonNoviembre.pdf").write_bytes(b"x")
    args = ["--config", str(tmp_path / "config.toml"), "--dry-run"]
    assert main(args, today=TODAY) == 2
    assert "--force" in capsys.readouterr().err
    assert main([*args, "--force"], today=TODAY) == 0


@pytest.mark.parametrize("text", ["Bono", "Bono=", "=10", "Bono=abc"])
def test_parse_item_rejects_invalid(text):
    with pytest.raises(InvoiceError):
        parse_item(text)


@pytest.mark.parametrize("text", ["2026-11-30", "31/02/2026", "30/13/2026", ""])
def test_parse_date_rejects_invalid(text):
    with pytest.raises(InvoiceError):
        parse_date(text)


def test_parse_date_accepts_spanish_format():
    assert parse_date("30/11/2026") == date(2026, 11, 30)


def test_cli_generates_pdf(tmp_path, capsys, template):
    import pymupdf

    config = Path(EXAMPLE).read_text().replace(
        'template = "templates/invoice_template.pdf"', f'template = "{template}"'
    )
    (tmp_path / "config.toml").write_text(config)
    args = ["--config", str(tmp_path / "config.toml"), "--item", "Bono=125"]
    assert main(args, today=TODAY) == 0
    pdf = tmp_path / "output" / "2026" / "TestPersonNoviembre.pdf"
    text = pymupdf.open(pdf)[0].get_text()
    assert "TEST-25" in text and "2.050" in text
    assert main(args, today=TODAY) == 2
    assert "--force" in capsys.readouterr().err


def test_cli_missing_template_is_a_clear_error(tmp_path, capsys):
    (tmp_path / "config.toml").write_text(Path(EXAMPLE).read_text())
    code = main(["--config", str(tmp_path / "config.toml")], today=date(2026, 11, 30))
    assert code == 2
    assert "template not found" in capsys.readouterr().err
