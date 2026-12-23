import sqlite3
from concurrent.futures import ThreadPoolExecutor
from threading import Event

import pytest

from invoice_generator.billing import BillingPeriod
from invoice_generator.config import EmailConfig
from invoice_generator.delivery import (
    ConfirmedRejection,
    DeliveryLog,
    DeliveryStatus,
    SimulatedTransport,
)
from invoice_generator.email_preview import EmailPreview
from invoice_generator.errors import InvoiceError


PERIOD = BillingPeriod(2026, 11)
EMAIL = EmailConfig("facturacion@example.com", ("tesoreria@example.com",))


@pytest.fixture
def preview(tmp_path):
    return EmailPreview("Factura Mes Noviembre", "Cuerpo sintético", tmp_path / "invoice.pdf", None)


def test_two_instances_cannot_send_the_same_period(tmp_path, preview):
    path = tmp_path / "log.sqlite3"
    first = DeliveryLog(path)
    second = DeliveryLog(path)
    started = Event()
    finish = Event()

    class SlowTransport:
        def send(self, email, preview):
            started.set()
            if not finish.wait(timeout=5):
                raise TimeoutError
            return "mensaje-sintetico"

    class UnexpectedTransport:
        def send(self, email, preview):
            pytest.fail("The second instance called the transport")

    with ThreadPoolExecutor() as executor:
        result = executor.submit(first.send, PERIOD, EMAIL, preview, SlowTransport())
        try:
            assert started.wait(timeout=5)
            assert second.status(PERIOD) is DeliveryStatus.UNVERIFIED
            with pytest.raises(InvoiceError, match="ya figura"):
                second.send(PERIOD, EMAIL, preview, UnexpectedTransport())
            with pytest.raises(InvoiceError, match="ya figura"):
                second.record_manual(PERIOD)
            with pytest.raises(InvoiceError, match="registro manual"):
                second.correct_manual(PERIOD, revision=0)
            with pytest.raises(InvoiceError, match="en curso"):
                second.review_attempt(PERIOD)
            with pytest.raises(InvoiceError, match="en curso"):
                second.reconcile(PERIOD, "", sent=False)
        finally:
            finish.set()
        assert result.result(timeout=5) is DeliveryStatus.SENT

    with pytest.raises(InvoiceError, match="registro manual"):
        second.correct_manual(PERIOD, revision=0)
    with sqlite3.connect(path) as connection:
        assert connection.execute(
            "SELECT period, status, message_id FROM deliveries"
        ).fetchall() == [("2026-11", "Enviado", "mensaje-sintetico")]


def test_confirmed_rejection_allows_retry(tmp_path, preview):
    class RejectingTransport:
        def send(self, email, preview):
            raise ConfirmedRejection

    log = DeliveryLog(tmp_path / "log.sqlite3")
    with pytest.raises(InvoiceError, match="volver a intentarlo"):
        log.send(PERIOD, EMAIL, preview, RejectingTransport())
    assert log.status(PERIOD) is None
    assert log.send(PERIOD, EMAIL, preview, SimulatedTransport()) is DeliveryStatus.SENT


def test_correcting_existing_manual_record_preserves_history_and_rejects_stale_confirmation(tmp_path):
    path = tmp_path / "log.sqlite3"
    with sqlite3.connect(path) as connection:
        connection.execute(
            "CREATE TABLE deliveries (period TEXT PRIMARY KEY NOT NULL, status TEXT NOT NULL, "
            "message_id TEXT)"
        )
        connection.execute("INSERT INTO deliveries (period, status) VALUES ('2026-11', 'Enviado')")

    first = DeliveryLog(path)
    second = DeliveryLog(path)
    original = first.record(PERIOD)
    assert original.status is DeliveryStatus.SENT
    assert original.manual_revision is not None
    first.correct_manual(PERIOD, original.manual_revision)

    assert DeliveryLog(path).status(PERIOD) is None
    second.record_manual(PERIOD)
    with pytest.raises(InvoiceError, match="registro manual"):
        first.correct_manual(PERIOD, original.manual_revision)
    assert second.status(PERIOD) is DeliveryStatus.SENT

    with sqlite3.connect(path) as connection:
        assert connection.execute(
            "SELECT period FROM manual_corrections WHERE corrected_at IS NOT NULL"
        ).fetchall() == [("2026-11",)]


def test_reconciling_legacy_attempt_and_rejecting_stale_confirmation(tmp_path, preview):
    class UncertainTransport:
        def send(self, email, preview):
            raise TimeoutError

    path = tmp_path / "log.sqlite3"
    with sqlite3.connect(path) as connection:
        connection.execute(
            "CREATE TABLE deliveries (period TEXT PRIMARY KEY NOT NULL, status TEXT NOT NULL, "
            "message_id TEXT)"
        )
        connection.execute("INSERT INTO deliveries (period, status) VALUES ('2026-11', 'Por verificar')")

    first = DeliveryLog(path)
    second = DeliveryLog(path)
    legacy_attempt = first.review_attempt(PERIOD)
    second.reconcile(PERIOD, legacy_attempt, sent=False)
    assert first.status(PERIOD) is None

    assert second.send(PERIOD, EMAIL, preview, UncertainTransport()) is DeliveryStatus.UNVERIFIED
    with pytest.raises(InvoiceError, match="cambió"):
        first.reconcile(PERIOD, legacy_attempt, sent=False)

    second.reconcile(PERIOD, second.review_attempt(PERIOD), sent=True)
    assert DeliveryLog(path).status(PERIOD) is DeliveryStatus.SENT
    with pytest.raises(InvoiceError, match="registro manual"):
        first.correct_manual(PERIOD, revision=0)
    with pytest.raises(InvoiceError, match="ya figura"):
        first.send(PERIOD, EMAIL, preview, SimulatedTransport())
    with sqlite3.connect(path) as connection:
        assert connection.execute("SELECT message_id FROM deliveries").fetchone() == (None,)
        assert connection.execute(
            "SELECT period, outcome FROM reconciliations WHERE resolved_at IS NOT NULL ORDER BY id"
        ).fetchall() == [("2026-11", "Pendiente"), ("2026-11", "Enviado")]
