from collections.abc import Iterator

import httpx
import pytest
from fastapi import status
from fastapi.testclient import TestClient
from opentelemetry.sdk.trace import Event, ReadableSpan
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.trace import SpanKind, Status, StatusCode

from rinde.config import Settings
from rinde.main import create_app
from rinde.shared.infrastructure import telemetry
from rinde.shared.infrastructure.telemetry import (
    SERVICE_NAME,
    AllowlistSpanExporter,
    Tracing,
    otlp_tracing,
)
from tests.fakes import FakeDatabaseProbe

ACCOUNT_ID = "6f1c2d4e-0000-4000-8000-000000000001"


@pytest.fixture
def exported() -> InMemorySpanExporter:
    return InMemorySpanExporter()


@pytest.fixture
def tracing(exported: InMemorySpanExporter) -> Iterator[Tracing]:
    tracing = Tracing(exported, version="abc123", environment="test", processor=SimpleSpanProcessor)
    yield tracing
    tracing.shutdown()


def _span(**overrides: object) -> ReadableSpan:
    values: dict[str, object] = {
        "name": "GET /api/accounts/{account_id}",
        "attributes": {},
        "events": (),
        "kind": SpanKind.SERVER,
        "status": Status(StatusCode.UNSET),
        "start_time": 1,
        "end_time": 2,
    } | overrides
    return ReadableSpan(**values)  # type: ignore[arg-type]


def test_allowlist_keeps_only_named_attributes(exported: InMemorySpanExporter) -> None:
    span = _span(
        attributes={
            "http.request.method": "GET",
            "http.route": "/api/accounts/{account_id}",
            "http.response.status_code": 200,
            "url.query": "q=sueldo",
            "url.full": "https://api.pwnedpasswords.com/range/ABCDE",
            "client.address": "203.0.113.7",
            "user_agent.original": "Mozilla/5.0",
        }
    )

    AllowlistSpanExporter(exported).export([span])

    (sent,) = exported.get_finished_spans()
    assert dict(sent.attributes or {}) == {
        "http.request.method": "GET",
        "http.route": "/api/accounts/{account_id}",
        "http.response.status_code": 200,
    }
    assert (sent.name, sent.kind, sent.start_time, sent.end_time) == (
        span.name,
        span.kind,
        span.start_time,
        span.end_time,
    )


def test_allowlist_keeps_only_the_exception_type(exported: InMemorySpanExporter) -> None:
    message = "Key (username)=(ana) already exists"
    span = _span(
        status=Status(StatusCode.ERROR, f"IntegrityError: {message}"),
        events=[
            Event(
                "exception",
                {
                    "exception.type": "IntegrityError",
                    "exception.message": message,
                    "exception.stacktrace": f"Traceback ...\n{message}",
                },
            )
        ],
    )

    AllowlistSpanExporter(exported).export([span])

    (sent,) = exported.get_finished_spans()
    assert sent.status.status_code is StatusCode.ERROR
    assert sent.status.description is None
    (event,) = sent.events
    assert event.name == "exception"
    assert dict(event.attributes or {}) == {"exception.type": "IntegrityError"}


def test_allowlist_forwards_shutdown_and_flush() -> None:
    inner = InMemorySpanExporter()
    exporter = AllowlistSpanExporter(inner)

    assert exporter.force_flush() is True
    exporter.shutdown()
    exporter.export([_span()])

    assert inner.get_finished_spans() == ()


def _app_client(settings: Settings, tracing: Tracing) -> TestClient:
    probe = FakeDatabaseProbe(reachable=True)
    return TestClient(create_app(settings, database_probe=probe, tracing=tracing))


def test_api_request_leaves_a_span_without_query_address_or_agent(
    settings: Settings, tracing: Tracing, exported: InMemorySpanExporter
) -> None:
    with _app_client(settings, tracing) as client:
        response = client.get(
            f"/api/accounts/{ACCOUNT_ID}?q=sueldo",
            headers={"User-Agent": "Mozilla/5.0", "X-Forwarded-For": "203.0.113.7"},
        )

    assert response.status_code == status.HTTP_401_UNAUTHORIZED
    (span,) = [s for s in exported.get_finished_spans() if s.kind is SpanKind.SERVER]
    assert span.name == "GET /api/accounts/{account_id}"
    assert dict(span.attributes or {}) == {
        "http.request.method": "GET",
        "http.route": "/api/accounts/{account_id}",
        "http.response.status_code": 401,
        "url.scheme": "http",
        "network.protocol.version": "1.1",
        "server.address": "testserver",
        "server.port": 80,
    }
    assert span.resource.attributes["service.name"] == SERVICE_NAME
    assert span.resource.attributes["service.version"] == "abc123"
    assert span.resource.attributes["deployment.environment.name"] == "test"


def test_incoming_trace_context_is_ignored(
    settings: Settings, tracing: Tracing, exported: InMemorySpanExporter
) -> None:
    outside_trace = "4bf92f3577b34da6a3ce929d0e0e4736"

    with _app_client(settings, tracing) as client:
        client.get(
            f"/api/accounts/{ACCOUNT_ID}",
            headers={"traceparent": f"00-{outside_trace}-00f067aa0ba902b7-01"},
        )

    (span,) = [s for s in exported.get_finished_spans() if s.kind is SpanKind.SERVER]
    assert span.parent is None
    assert span.context is not None
    assert format(span.context.trace_id, "032x") != outside_trace


def test_health_checks_leave_no_span(
    settings: Settings, tracing: Tracing, exported: InMemorySpanExporter
) -> None:
    with _app_client(settings, tracing) as client:
        assert client.get("/api/health/live").status_code == status.HTTP_200_OK

    assert exported.get_finished_spans() == ()


@pytest.mark.anyio
async def test_external_call_keeps_the_host_and_sends_no_trace_header(
    tracing: Tracing, exported: InMemorySpanExporter
) -> None:
    sent_headers: list[httpx.Headers] = []

    def respond(request: httpx.Request) -> httpx.Response:
        sent_headers.append(request.headers)
        return httpx.Response(status.HTTP_200_OK, text="")

    async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
        tracing.instrument_client(client)
        await client.get("https://api.pwnedpasswords.com/range/ABCDE")

    (span,) = exported.get_finished_spans()
    assert span.kind is SpanKind.CLIENT
    attributes = dict(span.attributes or {})
    assert attributes["server.address"] == "api.pwnedpasswords.com"
    assert attributes["http.response.status_code"] == status.HTTP_200_OK
    assert "ABCDE" not in str(attributes)
    assert "traceparent" not in sent_headers[0]


def test_tracing_is_off_without_endpoint(settings: Settings) -> None:
    assert settings.otlp_endpoint is None
    app = create_app(settings, database_probe=FakeDatabaseProbe(reachable=True))

    assert not getattr(app, "_is_instrumented_by_opentelemetry", False)


def test_otlp_tracing_sends_to_the_traces_path_of_the_endpoint(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    endpoints: list[str] = []

    class RecordingExporter(InMemorySpanExporter):
        def __init__(self, *, endpoint: str) -> None:
            super().__init__()
            endpoints.append(endpoint)

    monkeypatch.setattr(telemetry, "OTLPSpanExporter", RecordingExporter)

    tracing = otlp_tracing(
        "https://otlp.example.com/otlp/", version="abc123", environment="production"
    )
    tracing.shutdown()

    assert endpoints == ["https://otlp.example.com/otlp/v1/traces"]


def _exporter_for(*, endpoint: str) -> InMemorySpanExporter:
    return InMemorySpanExporter()


def test_tracing_turns_on_with_an_endpoint(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(telemetry, "OTLPSpanExporter", _exporter_for)
    configured = settings.model_copy(update={"otlp_endpoint": "http://localhost:4318"})

    app = create_app(configured, database_probe=FakeDatabaseProbe(reachable=True))
    with TestClient(app):
        assert getattr(app, "_is_instrumented_by_opentelemetry", False)
