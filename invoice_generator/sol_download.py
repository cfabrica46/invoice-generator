"""Observe Chrome's own downloads, without scanning the user's Downloads folder."""

import asyncio
import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Callable
from urllib.parse import urlsplit

from playwright.async_api import Page

from .errors import InvoiceError
from .rhe import Receipt, read_receipt
from .sol import CONSULTATION, ISSUANCE


@dataclass(frozen=True)
class Draft:
    issued: date
    recipient: str
    currency: str
    amount: Decimal

    def matches(self, receipt: Receipt) -> bool:
        return (
            receipt.issued == self.issued
            and receipt.amount == self.amount
            and receipt.currency == self.currency
            and receipt.recipient.casefold() == " ".join(self.recipient.split()).casefold()
        )


def _official(url: str, module: str) -> bool:
    parts = urlsplit(url)
    return (
        parts.scheme == "https"
        and (parts.hostname or "").endswith(".sunat.gob.pe")
        and parts.path == module
    )


class SolDownload:
    """One download from the active SOL tab, tied to its Chrome download ID."""

    def __init__(self, page: Page, on_start: Callable[[], None]):
        self.page = page
        self.on_start = on_start
        self.module = ""
        self.guid: str | None = None
        self.multiple = False
        self.requested_number: str | None = None
        self.completed = asyncio.get_running_loop().create_future()

    async def listen(self) -> None:
        session = await self.page.context.new_cdp_session(self.page)
        tree = await session.send("Page.getFrameTree")
        self.frame_id = tree["frameTree"]["frame"]["id"]
        await session.send("Browser.setDownloadBehavior", {"behavior": "default", "eventsEnabled": True})
        session.on("Browser.downloadWillBegin", self._begin)
        session.on("Browser.downloadProgress", self._progress)

    def _begin(self, event: dict) -> None:
        if (
            not self.module or event["frameId"] != self.frame_id
            or not _official(event["url"], self.module)
            or not _official(self.page.url, self.module)
            or not event["suggestedFilename"].lower().endswith(".pdf")
        ):
            return
        if self.guid is not None:
            self.multiple = True
            return
        self.guid = event["guid"]
        self.on_start()

    def _progress(self, event: dict) -> None:
        if event["guid"] != self.guid or self.completed.done():
            return
        if event["state"] == "completed":
            self.completed.set_result(event.get("filePath"))
        elif event["state"] == "canceled":
            self.completed.set_result(None)

    async def _detail_number(self) -> str:
        text = await self.page.locator("body").inner_text()
        numbers = set(re.findall(r"\b(E\d{3})\s*-\s*(\d+)\b", text))
        if len(numbers) != 1 or await self.page.locator("#btnEmitir").is_visible():
            raise InvoiceError("No se pudo identificar un único recibo emitido en SOL.")
        return "-".join(numbers.pop())

    async def request_pdf(self) -> None:
        if self.module != CONSULTATION or not _official(self.page.url, CONSULTATION):
            raise InvoiceError("Abre el detalle en la consulta de emitidos de SOL.")
        button = self.page.get_by_text(
            re.compile(r"^\s*Descargar\s+en\s+Formato\s+PDF\s*$", re.I)
        ).filter(visible=True)
        if await button.count() != 1:
            raise InvoiceError("Abre un recibo por su número y deja visible la opción de descarga PDF.")
        self.requested_number = await self._detail_number()
        if not self.guid:
            await button.click(timeout=5000)

    async def receipt(self, draft: Draft | None = None) -> Receipt:
        if self.module != (ISSUANCE if draft else CONSULTATION):
            raise InvoiceError("La descarga no corresponde al paso actual de SOL.")
        try:
            path = await asyncio.wait_for(self.completed, timeout=45)
        except TimeoutError:
            raise InvoiceError("No se confirmó la descarga en Chrome.") from None
        if not path or self.page.is_closed() or not _official(self.page.url, self.module):
            raise InvoiceError("No se pudo verificar la descarga en SOL.")
        number = await self._detail_number()
        if self.multiple or (self.requested_number and number != self.requested_number):
            raise InvoiceError("No se pudo identificar un único recibo emitido en SOL.")
        receipt = read_receipt(Path(path))
        if receipt.number != number or (draft and not draft.matches(receipt)):
            raise InvoiceError("El PDF no coincide con el recibo de SOL o el borrador revisado.")
        return receipt
