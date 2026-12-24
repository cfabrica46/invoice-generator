import re
import tomllib
from dataclasses import dataclass
from pathlib import Path

from .billing import BillingPeriod
from .errors import InvoiceError
from .money import parse_amount
from .numbering import NumberReference
from .rates import ServiceRate, validate_rates


@dataclass(frozen=True)
class Config:
    issuer_name: str
    issuer_address: str
    invoice_prefix: str
    number_reference: NumberReference
    rates: tuple[ServiceRate, ...]
    template_path: Path
    output_dir: Path
    output_label: str


@dataclass(frozen=True)
class EmailConfig:
    sender: str
    recipients: tuple[str, ...]


@dataclass(frozen=True)
class RheConfig:
    recipient: str
    description: str
    observation: str
    currency: str
    clause: str
    payment_method: str


def load_rhe_config(path: Path) -> RheConfig:
    rhe = _section(_load_toml(path), "rhe")
    recipient = _text(rhe, "recipient", "rhe")
    description = _text(rhe, "description", "rhe")
    observation = rhe.get("observation", "")
    currency = rhe.get("currency", "USD")
    clause = rhe.get("clause", "A")
    if not 2 <= len(recipient) <= 100:
        raise InvoiceError("rhe.recipient debe tener entre 2 y 100 caracteres.")
    if not 6 <= len(description) <= 500:
        raise InvoiceError("rhe.description debe tener entre 6 y 500 caracteres.")
    if not isinstance(observation, str) or len(observation) > 500:
        raise InvoiceError("rhe.observation debe ser texto de hasta 500 caracteres.")
    if currency not in ("USD", "PEN") or clause not in ("A", "B"):
        raise InvoiceError("Revisa rhe.currency (USD/PEN) y rhe.clause (A/B).")
    return RheConfig(
        recipient, description, observation, currency, clause, _text(rhe, "payment_method", "rhe")
    )


def _load_toml(path: Path) -> dict:
    try:
        with path.open("rb") as handle:
            return tomllib.load(handle)
    except FileNotFoundError:
        raise InvoiceError(f"Configuration file not found: {path}") from None
    except tomllib.TOMLDecodeError as error:
        raise InvoiceError(f"Invalid configuration file {path}: {error}") from None
    except (OSError, UnicodeError):
        raise InvoiceError(f"Cannot read configuration file: {path}") from None


def load_config(path: Path) -> Config:
    path = Path(path)
    return parse_config(_load_toml(path), base_dir=path.parent)


def load_preview_config(path: Path) -> tuple[Config, EmailConfig]:
    path = Path(path)
    data = _load_toml(path)
    config = parse_config(data, base_dir=path.parent)
    email = _section(data, "email")
    sender = _email_address(email.get("sender"), "email.sender")
    recipients = email.get("recipients")
    if not isinstance(recipients, list) or not recipients:
        raise InvoiceError("email.recipients must be a non-empty list of email addresses")
    return config, EmailConfig(
        sender, tuple(_email_address(value, "email.recipients") for value in recipients)
    )


def load_test_email_config(path: Path) -> EmailConfig:
    email = _section(_load_toml(path), "email")
    sender = _email_address(email.get("sender"), "email.sender")
    recipient = _email_address(email.get("test_recipient"), "email.test_recipient")
    return EmailConfig(sender, (recipient,))


def _email_address(value: object, key: str) -> str:
    if isinstance(value, str):
        address = value.strip()
        if address.isprintable() and re.fullmatch(
            r"[^@\s<>,;]+@[A-Za-z0-9.-]+\.[A-Za-z0-9-]+", address
        ):
            return address
    raise InvoiceError(f"Invalid email address in {key}")


def _section(data: dict, name: str) -> dict:
    value = data.get(name)
    if not isinstance(value, dict):
        raise InvoiceError(f"Missing configuration section [{name}]")
    return value


def _text(section: dict, key: str, where: str) -> str:
    value = section.get(key)
    if not isinstance(value, str) or not value.strip():
        raise InvoiceError(f"Missing or empty configuration value {where}.{key}")
    return value.strip()


def _output_dir(paths: dict) -> str:
    value = _text(paths, "output_dir", "paths")
    if "{" in value:
        raise InvoiceError(
            f"paths.output_dir {value!r} must be a plain directory such as \"output\"; "
            "the year subfolder is added automatically"
        )
    return value


def parse_config(data: dict, base_dir: Path = Path(".")) -> Config:
    issuer = _section(data, "issuer")
    invoice = _section(data, "invoice")
    reference = _section(invoice, "reference")
    paths = _section(data, "paths")

    number = reference.get("number")
    if isinstance(number, bool) or not isinstance(number, int) or number < 1:
        raise InvoiceError("invoice.reference.number must be a positive integer")

    raw_rates = data.get("rates")
    if not isinstance(raw_rates, list):
        raise InvoiceError("Missing [[rates]] entries")
    rates = validate_rates(
        ServiceRate(
            BillingPeriod.parse(_text(r, "effective_from", "rates")),
            parse_amount(r.get("amount"), "rates.amount"),
        )
        for r in raw_rates
    )

    return Config(
        issuer_name=_text(issuer, "name", "issuer"),
        issuer_address=_text(issuer, "address", "issuer"),
        invoice_prefix=_text(invoice, "prefix", "invoice"),
        number_reference=NumberReference(
            BillingPeriod.parse(_text(reference, "period", "invoice.reference")), number
        ),
        rates=rates,
        template_path=base_dir / _text(paths, "template", "paths"),
        output_dir=base_dir / _output_dir(paths),
        output_label=_text(paths, "output_label", "paths"),
    )
