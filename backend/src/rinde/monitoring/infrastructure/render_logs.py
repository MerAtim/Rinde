"""Lee el registro de seguridad con la API de logs de Render (ADR-0040).

`GET /v1/logs` devuelve hasta 100 líneas por página y se pagina por tiempo:
`nextStartTime` y `nextEndTime` piden la página siguiente mientras `hasMore`.
La respuesta se valida como cualquier dato de un tercero: lo que no tiene la
forma esperada corta la lectura con `LogSourceUnavailableError`.

Antes de leer se confirma con `GET /v1/services/{id}` que el servicio existe y
es del espacio de trabajo configurado. Sin eso, un identificador equivocado
devolvería cero líneas y se leería como una hora tranquila. Una hora sin líneas
no alcanza como señal: en el plan Hobby la API se duerme si nadie la usa.
"""

from dataclasses import dataclass
from datetime import datetime
from urllib.parse import quote

import httpx

from rinde.monitoring.application.security_alerts import (
    APP_ID,
    LogBatch,
    LogSourceUnavailableError,
)
from rinde.shared.infrastructure.http import SourceUnavailableError, get_json

API_BASE = "https://api.render.com/v1"
PAGE_SIZE = 100
MAX_PAGES = 50
"""Hasta 5000 líneas por hora. Más que eso ya es una anomalía y se avisa igual."""
TIMEOUT_SECONDS = 15.0
ATTEMPTS = 3
"""Corre una vez por hora y nadie espera la respuesta: se insiste más que en la API."""
BACKOFF_SECONDS = 2.0
# Una página trae 100 líneas cortas: unos 50 KB. El tope deja margen.
MAX_RESPONSE_BYTES = 1024 * 1024


class RenderLogSource:
    def __init__(
        self,
        client: httpx.AsyncClient,
        *,
        owner_id: str,
        service_id: str,
        backoff_seconds: float = BACKOFF_SECONDS,
    ) -> None:
        self._client = client
        self._owner_id = owner_id
        self._service_id = service_id
        self._backoff_seconds = backoff_seconds
        self._service_checked = False

    async def security_lines(self, start: datetime, end: datetime) -> LogBatch:
        if not self._service_checked:
            await self._check_service()
            self._service_checked = True
        messages: list[str] = []
        page_start, page_end = start, end
        for _ in range(MAX_PAGES):
            url = httpx.URL(
                f"{API_BASE}/logs",
                params={
                    "ownerId": self._owner_id,
                    "resource": self._service_id,
                    "startTime": page_start.isoformat(),
                    "endTime": page_end.isoformat(),
                    "direction": "forward",
                    "text": APP_ID,
                    "limit": PAGE_SIZE,
                },
            )
            page = _parse_page(await self._get(str(url)))
            messages.extend(page.messages)
            if page.next_window is None:
                return LogBatch(messages, truncated=False)
            page_start, page_end = page.next_window
        return LogBatch(messages, truncated=True)

    async def _check_service(self) -> None:
        body = await self._get(f"{API_BASE}/services/{quote(self._service_id, safe='')}")
        if not isinstance(body, dict) or body.get("id") != self._service_id:
            raise LogSourceUnavailableError("el servicio configurado no existe")
        if body.get("ownerId") != self._owner_id:
            raise LogSourceUnavailableError("el servicio es de otro espacio de trabajo")

    async def _get(self, url: str) -> object:
        try:
            return await get_json(
                self._client,
                url,
                timeout_seconds=TIMEOUT_SECONDS,
                max_bytes=MAX_RESPONSE_BYTES,
                attempts=ATTEMPTS,
                backoff_seconds=self._backoff_seconds,
            )
        except SourceUnavailableError as error:
            # Solo el motivo: la dirección lleva los identificadores de Render,
            # y la salida del workflow es pública.
            raise LogSourceUnavailableError(f"Render {error.reason}") from error


@dataclass(frozen=True, slots=True)
class _Page:
    messages: list[str]
    next_window: tuple[datetime, datetime] | None


def _parse_page(body: object) -> _Page:
    if not isinstance(body, dict):
        raise LogSourceUnavailableError("la respuesta no es un objeto")
    logs = body.get("logs")
    if not isinstance(logs, list):
        raise LogSourceUnavailableError("falta la lista de logs")
    messages = [
        entry["message"]
        for entry in logs
        if isinstance(entry, dict) and isinstance(entry.get("message"), str)
    ]
    if body.get("hasMore") is not True:
        return _Page(messages, None)
    try:
        next_window = (
            datetime.fromisoformat(str(body["nextStartTime"])),
            datetime.fromisoformat(str(body["nextEndTime"])),
        )
    except (KeyError, ValueError) as error:
        raise LogSourceUnavailableError("hasMore sin la ventana siguiente") from error
    return _Page(messages, next_window)
