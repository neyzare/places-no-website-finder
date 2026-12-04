"""Client async pour places:searchText, avec concurrence limitée, retry et plafond de budget."""

import asyncio
import logging
from types import TracebackType
from typing import Any, Self

import httpx
from tenacity import (
    retry,
    retry_if_exception,
    stop_after_attempt,
    wait_exponential_jitter,
)

from restaurants_sans_site import config
from restaurants_sans_site.models import Cell

log = logging.getLogger(__name__)


class BudgetExceeded(Exception):
    """Le plafond --max-requests serait dépassé par la prochaine requête facturée."""


def _is_retryable(exc: BaseException) -> bool:
    if isinstance(exc, httpx.HTTPStatusError):
        return exc.response.status_code == 429 or exc.response.status_code >= 500
    return isinstance(exc, httpx.TransportError)


class PlacesClient:
    """Seules les requêtes au FieldMask complet (SKU Enterprise) comptent dans le budget."""

    def __init__(self, api_key: str, max_requests: int | None = None) -> None:
        self._http = httpx.AsyncClient(
            timeout=config.HTTP_TIMEOUT_S,
            headers={"X-Goog-Api-Key": api_key, "Content-Type": "application/json"},
        )
        self._sem = asyncio.Semaphore(config.MAX_CONCURRENCY)
        self.max_requests = max_requests
        self.billed_requests = 0
        self.free_requests = 0

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        await self._http.aclose()

    def _reserve(self, billed: bool) -> None:
        # Réservé avant l'appel (pas d'await entre test et incrément) pour rester exact en async.
        if not billed:
            self.free_requests += 1
            return
        if self.max_requests is not None and self.billed_requests >= self.max_requests:
            raise BudgetExceeded(f"plafond de {self.max_requests} requêtes facturées atteint")
        self.billed_requests += 1

    @retry(
        retry=retry_if_exception(_is_retryable),
        wait=wait_exponential_jitter(initial=1, max=30),
        stop=stop_after_attempt(5),
        reraise=True,
    )
    async def _post(self, body: dict[str, Any], field_mask: str) -> dict[str, Any]:
        async with self._sem:
            resp = await self._http.post(
                config.SEARCH_URL, json=body, headers={"X-Goog-FieldMask": field_mask}
            )
        if resp.is_error:
            log.warning("searchText HTTP %s : %s", resp.status_code, resp.text[:300])
        resp.raise_for_status()
        result: dict[str, Any] = resp.json()
        return result

    async def search_cell(self, cell: Cell, field_mask: str) -> list[dict[str, Any]]:
        """Toutes les pages (max 3) de restaurants dans le rectangle de la cellule."""
        billed = field_mask != config.IDS_FIELD_MASK
        body: dict[str, Any] = {
            "textQuery": "restaurant",
            "includedType": "restaurant",
            "strictTypeFiltering": True,
            "pageSize": config.PAGE_SIZE,
            "locationRestriction": cell.rectangle(),
        }
        places: list[dict[str, Any]] = []
        for _ in range(config.MAX_PAGES):
            self._reserve(billed)
            data = await self._post(body, field_mask)
            places.extend(data.get("places", []))
            token = data.get("nextPageToken")
            if not token:
                break
            body = {**body, "pageToken": token}
        return places
