"""Lectura del registro con la API de Render: paginación, validación y fallas (ADR-0040)."""

import json
from datetime import UTC, datetime

import httpx
import pytest

from rinde.monitoring.application.security_alerts import LogSourceUnavailableError
from rinde.monitoring.infrastructure import render_logs
from rinde.monitoring.infrastructure.render_logs import RenderLogSource

pytestmark = pytest.mark.anyio

START = datetime(2026, 12, 18, 14, tzinfo=UTC)
END = datetime(2026, 12, 18, 15, tzinfo=UTC)


def source(client: httpx.AsyncClient) -> RenderLogSource:
    return RenderLogSource(client, owner_id="tea-owner", service_id="srv-api")


async def test_it_asks_for_the_window_of_the_service_and_follows_the_pages() -> None:
    requests: list[httpx.Request] = []
    pages = [
        {
            "hasMore": True,
            "nextStartTime": "2026-12-18T14:30:00Z",
            "nextEndTime": "2026-12-18T15:00:00Z",
            "logs": [{"id": "1", "message": "uno"}, {"id": "2", "message": "dos"}],
        },
        {"hasMore": False, "logs": [{"id": "3", "message": "tres"}, {"id": "4"}]},
    ]

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, json=pages[len(requests) - 1])

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        batch = await source(client).security_lines(START, END)

    assert list(batch.messages) == ["uno", "dos", "tres"]
    assert not batch.truncated
    first, second = (request.url.params for request in requests)
    assert first["ownerId"] == "tea-owner"
    assert first["resource"] == "srv-api"
    assert first["startTime"] == START.isoformat()
    assert first["endTime"] == END.isoformat()
    assert first["text"] == "rinde.api"
    assert second["startTime"] == "2026-12-18T14:30:00+00:00"


async def test_it_stops_at_the_page_limit_and_says_the_batch_is_partial(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(render_logs, "MAX_PAGES", 2)
    endless = {
        "hasMore": True,
        "nextStartTime": "2026-12-18T14:30:00Z",
        "nextEndTime": "2026-12-18T15:00:00Z",
        "logs": [{"message": "x"}],
    }

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(lambda _: httpx.Response(200, json=endless))
    ) as client:
        batch = await source(client).security_lines(START, END)

    assert batch.truncated
    assert len(batch.messages) == 2


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(401, json={"message": "unauthorized"}),
        httpx.Response(200, content=b"no es json"),
        httpx.Response(200, json=["no", "es", "un", "objeto"]),
        httpx.Response(200, json={"hasMore": False}),
        httpx.Response(200, json={"hasMore": True, "logs": []}),
    ],
)
async def test_an_unusable_answer_is_reported_not_taken_as_silence(
    response: httpx.Response,
) -> None:
    async with httpx.AsyncClient(transport=httpx.MockTransport(lambda _: response)) as client:
        with pytest.raises(LogSourceUnavailableError):
            await source(client).security_lines(START, END)


async def test_a_failure_does_not_leak_the_api_key() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["Authorization"] == "Bearer clave-secreta"
        return httpx.Response(503)

    async with httpx.AsyncClient(
        headers={"Authorization": "Bearer clave-secreta"},
        transport=httpx.MockTransport(handler),
    ) as client:
        with pytest.raises(LogSourceUnavailableError) as raised:
            await source(client).security_lines(START, END)

    assert "clave-secreta" not in repr(raised.value.__cause__)
    assert "clave-secreta" not in json.dumps(str(raised.value))
