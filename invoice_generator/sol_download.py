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

    async def receipt(self, draft: Draft | None = None) -> Receipt:
        if self.module != (ISSUANCE if draft else CONSULTATION):
            raise InvoiceError("La descarga no corresponde al paso actual de SOL.")
        try:
            path = await asyncio.wait_for(self.completed, timeout=45)
        except TimeoutError:
            raise InvoiceError("No se confirmó la descarga en Chrome.") from None
        if not path or self.page.is_closed() or not _official(self.page.url, self.module):
            raise InvoiceError("No se pudo verificar la descarga en SOL.")
        text = await self.page.locator("body").inner_text()
        numbers = set(re.findall(r"\b(E\d{3})\s*-\s*(\d+)\b", text))
        preview = await self.page.locator("#btnEmitir").is_visible()
        if self.multiple or len(numbers) != 1 or preview:
            raise InvoiceError("No se pudo identificar un único recibo emitido en SOL.")
        receipt = read_receipt(Path(path))
        if receipt.number != "-".join(numbers.pop()) or (draft and not draft.matches(receipt)):
            raise InvoiceError("El PDF no coincide con el recibo de SOL o el borrador revisado.")
        return receipt
