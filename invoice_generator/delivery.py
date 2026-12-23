import sqlite3
from contextlib import closing, contextmanager
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Protocol
from uuid import uuid4

from .billing import BillingPeriod
from .config import EmailConfig
from .email_preview import EmailPreview
from .errors import InvoiceError


class DeliveryStatus(StrEnum):
    SENT = "Enviado"
    UNVERIFIED = "Por verificar"


@dataclass(frozen=True)
class DeliveryRecord:
    status: DeliveryStatus
    manual_revision: int | None
    attempt_id: str | None


class ConfirmedRejection(Exception):
    """The transport guarantees that it did not accept the message."""


class Transport(Protocol):
    def send(self, email: EmailConfig, preview: EmailPreview) -> str:
        """Return the accepted message ID, or raise ConfirmedRejection if safe to retry."""


class SimulatedTransport:
    def send(self, email: EmailConfig, preview: EmailPreview) -> str:
        return f"simulado-{uuid4()}"


class DeliveryLog:
    def __init__(self, path: Path):
        self.path = path.resolve()
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            connection.execute("""
                CREATE TABLE IF NOT EXISTS deliveries (
                    period TEXT PRIMARY KEY NOT NULL,
                    status TEXT NOT NULL CHECK (status IN ('Enviado', 'Por verificar')),
                    message_id TEXT,
                    attempt_id TEXT
                )
            """)
            columns = {column[1] for column in connection.execute("PRAGMA table_info(deliveries)")}
            if "attempt_id" not in columns:
                connection.execute("ALTER TABLE deliveries ADD COLUMN attempt_id TEXT")
            connection.execute("""
                CREATE TABLE IF NOT EXISTS manual_corrections (
                    id INTEGER PRIMARY KEY,
                    period TEXT NOT NULL,
                    corrected_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
            """)
            connection.execute("""
                CREATE TABLE IF NOT EXISTS reconciliations (
                    id INTEGER PRIMARY KEY,
                    period TEXT NOT NULL,
                    outcome TEXT NOT NULL CHECK (outcome IN ('Enviado', 'Pendiente')),
                    resolved_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
            """)

    @contextmanager
    def _connect(self):
        try:
            with closing(sqlite3.connect(self.path)) as connection, connection:
                yield connection
        except sqlite3.Error as error:
            raise InvoiceError(f"No se pudo acceder al registro SQLite: {self.path}.") from error

    def status(self, period: BillingPeriod) -> DeliveryStatus | None:
        record = self.record(period)
        return record.status if record else None

    def record(self, period: BillingPeriod) -> DeliveryRecord | None:
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT status, message_id, attempt_id,
                       COALESCE((SELECT MAX(id) FROM manual_corrections
                                 WHERE period = deliveries.period), 0)
                FROM deliveries
                WHERE period = ?
                """,
                (str(period),),
            ).fetchone()
        if row is None:
            return None
        status, message_id, attempt_id, revision = row
        status = DeliveryStatus(status)
        manual_revision = None
        if status is DeliveryStatus.SENT and message_id is None and attempt_id is None:
            manual_revision = revision
        # Older uncertain rows do not have an attempt ID.
        review_id = (attempt_id or "") if status is DeliveryStatus.UNVERIFIED else None
        return DeliveryRecord(status, manual_revision, review_id)

    def _insert(
        self, period: BillingPeriod, status: DeliveryStatus, attempt_id: str | None = None
    ) -> None:
        with self._connect() as connection:
            inserted = connection.execute(
                "INSERT INTO deliveries (period, status, attempt_id) VALUES (?, ?, ?) "
                "ON CONFLICT (period) DO NOTHING",
                (str(period), status, attempt_id),
            ).rowcount
            if not inserted:
                raise InvoiceError(f"El período {period} ya figura en el registro.")

    def record_manual(self, period: BillingPeriod) -> None:
        self._insert(period, DeliveryStatus.SENT)

    def correct_manual(self, period: BillingPeriod, revision: int) -> None:
        with self._connect() as connection:
            # The last correction identifies the manual record the operator reviewed.
            # A confirmation left open must not remove a later manual registration.
            removed = connection.execute(
                """
                DELETE FROM deliveries
                WHERE period = ? AND status = ? AND message_id IS NULL AND attempt_id IS NULL
                  AND COALESCE((SELECT MAX(id) FROM manual_corrections
                                WHERE period = deliveries.period), 0) = ?
                """,
                (str(period), DeliveryStatus.SENT, revision),
            ).rowcount
            if not removed:
                raise InvoiceError(
                    f"No se pudo corregir {period}: el registro manual cambió o no existe."
                )
            connection.execute("INSERT INTO manual_corrections (period) VALUES (?)", (str(period),))

    @contextmanager
    def _lock_attempt(self, period: BillingPeriod):
        # A separate lock file lets us commit the reservation and still hold a
        # per-period lock that SQLite releases if the sender stops.
        path = self.path.with_name(f"{self.path.name}.{period}.lock")
        try:
            with closing(sqlite3.connect(path, timeout=0)) as lock:
                try:
                    lock.execute("BEGIN IMMEDIATE")
                except sqlite3.OperationalError as error:
                    if error.sqlite_errorcode != sqlite3.SQLITE_BUSY:
                        raise
                    raise InvoiceError(
                        f"El período {period} ya figura en un envío o conciliación en curso. "
                        "Espera a que termine."
                    ) from None
                yield
        except sqlite3.Error as error:
            raise InvoiceError(f"No se pudo bloquear el registro de {period}: {path}.") from error

    def review_attempt(self, period: BillingPeriod) -> str:
        with self._lock_attempt(period):
            record = self.record(period)
            if record is None or record.attempt_id is None:
                raise InvoiceError(f"No hay un envío por verificar para {period}.")
            return record.attempt_id

    def reconcile(self, period: BillingPeriod, attempt_id: str, sent: bool) -> None:
        with self._lock_attempt(period), self._connect() as connection:
            reviewed_attempt = (str(period), DeliveryStatus.UNVERIFIED, attempt_id)
            if sent:
                changed = connection.execute(
                    "UPDATE deliveries SET status = ?, attempt_id = ? "
                    "WHERE period = ? AND status = ? AND COALESCE(attempt_id, '') = ?",
                    (DeliveryStatus.SENT, attempt_id or str(uuid4()), *reviewed_attempt),
                ).rowcount
            else:
                changed = connection.execute(
                    "DELETE FROM deliveries "
                    "WHERE period = ? AND status = ? AND COALESCE(attempt_id, '') = ?",
                    reviewed_attempt,
                ).rowcount
            if not changed:
                raise InvoiceError(f"El envío por verificar de {period} cambió. Revisa el estado actual.")
            connection.execute(
                "INSERT INTO reconciliations (period, outcome) VALUES (?, ?)",
                (str(period), DeliveryStatus.SENT if sent else "Pendiente"),
            )

    def send(
        self,
        period: BillingPeriod,
        email: EmailConfig,
        preview: EmailPreview,
        transport: Transport,
    ) -> DeliveryStatus:
        if preview.attachment_error:
            raise InvoiceError(f"{preview.attachment_error} Ruta: {preview.attachment}")

        with self._lock_attempt(period):
            # Commit before contacting the transport. If the process stops mid-send,
            # the next instance must treat the result as uncertain.
            self._insert(period, DeliveryStatus.UNVERIFIED, str(uuid4()))
            try:
                message_id = transport.send(email, preview)
            except ConfirmedRejection as error:
                with self._connect() as connection:
                    connection.execute("DELETE FROM deliveries WHERE period = ?", (str(period),))
                reason = str(error) or "El transporte rechazó el correo."
                raise InvoiceError(f"{reason} Puedes volver a intentarlo.") from None
            except Exception:
                return DeliveryStatus.UNVERIFIED

            if not message_id:
                return DeliveryStatus.UNVERIFIED
            with self._connect() as connection:
                connection.execute(
                    "UPDATE deliveries SET status = ?, message_id = ? WHERE period = ?",
                    (DeliveryStatus.SENT, message_id, str(period)),
                )
            return DeliveryStatus.SENT
