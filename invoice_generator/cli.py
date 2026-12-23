import argparse
import sys
from datetime import date, datetime
from pathlib import Path

from .billing import BillingPeriod
from .config import load_config
from .errors import InvoiceError
from .invoice import Invoice, build_invoice, make_item
from .money import format_amount
from .output import ensure_writable, output_path
from .pdf import render_invoice


def parse_item(text: str):
    description, separator, amount = text.rpartition("=")
    if not separator:
        raise InvoiceError(f"Invalid --item {text!r}: expected 'DESCRIPTION=AMOUNT'")
    return make_item(description, amount)


def parse_date(text: str) -> date:
    try:
        return datetime.strptime(text, "%d/%m/%Y").date()
    except ValueError:
        raise InvoiceError(f"Invalid date {text!r}: expected DD/MM/YYYY") from None


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Monthly invoice generator")
    parser.add_argument("--config", type=Path, default=Path("config.toml"))
    parser.add_argument("--period", help="Billing period YYYY-MM (default: current month)")
    parser.add_argument("--date", dest="issue_date", help="Issue date DD/MM/YYYY (default: today)")
    parser.add_argument("--amount", help="Service amount override in whole USD")
    parser.add_argument("--invoice-number", type=int, help="Invoice number override")
    parser.add_argument("--item", action="append", default=[], metavar="DESCRIPTION=AMOUNT")
    parser.add_argument("--dry-run", action="store_true", help="Print the summary without writing a PDF")
    parser.add_argument("--force", action="store_true", help="Overwrite an existing output file")
    return parser


def summarize(invoice: Invoice) -> str:
    lines = [
        f"ID de Factura: {invoice.invoice_id}",
        f"Fecha:         {invoice.issue_date:%d/%m/%Y}",
        f"Servicio:      {invoice.service_description}  {format_amount(invoice.service_amount)}",
    ]
    lines += [f"               {i.description}  {format_amount(i.amount)}" for i in invoice.items]
    lines.append(f"Monto a Pagar: {format_amount(invoice.total)}")
    return "\n".join(lines)


def main(argv=None, today: date | None = None) -> int:
    args = build_parser().parse_args(argv)
    today = today or date.today()
    try:
        config = load_config(args.config)
        period = BillingPeriod.parse(args.period) if args.period else BillingPeriod.from_date(today)
        invoice = build_invoice(
            config,
            period,
            parse_date(args.issue_date) if args.issue_date else today,
            service_amount=args.amount,
            invoice_number_override=args.invoice_number,
            items=tuple(parse_item(text) for text in args.item),
        )
        target = output_path(config, period)
        ensure_writable(target, args.force)
        if not args.dry_run:
            if not config.template_path.is_file():
                raise InvoiceError(f"PDF template not found: {config.template_path}")
            render_invoice(invoice, config, config.template_path, target, args.force)
    except InvoiceError as error:
        print(f"Error: {error}", file=sys.stderr)
        return 2
    print(summarize(invoice))
    print(f"Dry run, no file written: {target}" if args.dry_run else f"Written: {target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
