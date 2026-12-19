"""El cliente HTTP compartido: reintentos y el motivo de cada falla."""

import httpx
import pytest

from rinde.shared.infrastructure.http import SourceUnavailableError, get_json

pytestmark = pytest.mark.anyio

URL = "https://fuente.example/datos?id=secreto"


def _raises(exception: Exception) -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        raise exception

    return httpx.MockTransport(handler)


@pytest.mark.parametrize(
    ("transport", "reason"),
    [
        (httpx.MockTransport(lambda _: httpx.Response(401)), "respondió HTTP 401"),
        (httpx.MockTransport(lambda _: httpx.Response(503)), "respondió HTTP 503"),
        (
            httpx.MockTransport(lambda _: httpx.Response(200, content=b"{")),
            "la respuesta no es JSON",
        ),
        (
            httpx.MockTransport(lambda _: httpx.Response(200, content=b"1" * 11)),
            "la respuesta es demasiado grande",
        ),
        (_raises(httpx.ReadTimeout("lento")), "no respondió a tiempo"),
        (_raises(httpx.ConnectError("caído")), "error de red"),
    ],
)
async def test_each_failure_carries_a_reason_without_the_address(
    transport: httpx.MockTransport, reason: str
) -> None:
    async with httpx.AsyncClient(transport=transport) as client:
        with pytest.raises(SourceUnavailableError) as raised:
            await get_json(client, URL, timeout_seconds=1, backoff_seconds=0, max_bytes=10)

    assert raised.value.reason == reason
    assert "secreto" not in raised.value.reason


async def test_attempts_can_be_raised_for_jobs_that_nobody_waits_for() -> None:
    calls: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(502)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(SourceUnavailableError):
            await get_json(client, URL, timeout_seconds=1, backoff_seconds=0, attempts=4)

    assert len(calls) == 4
