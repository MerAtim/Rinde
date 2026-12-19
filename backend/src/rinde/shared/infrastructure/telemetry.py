"""Trazas con OpenTelemetry (ADR-0042).

Una traza es el recorrido de un pedido: cuánto tardó la API en responder y,
adentro, cada consulta a la base y cada llamada a una fuente externa. Se mandan
por OTLP a un servicio externo, así que nada sale sin pasar por una lista
blanca: un atributo que no está nombrado acá se descarta antes de exportar.

Qué queda afuera, por diseño y no por cuidado de quien instrumenta:

* La consulta de la URL (`?q=...`): los filtros viven ahí (ADR-0020) y pueden
  traer texto que escribió el usuario.
* La IP y el navegador de quien llama: son datos personales que no hacen falta
  para medir tiempos (Ley 25.326, art. 4).
* La URL completa de las llamadas externas: la de Pwned Passwords lleva el
  comienzo del hash de la contraseña. Queda solo el host.
* El mensaje y la traza de las excepciones, y la descripción del estado: un
  error de la base puede citar el valor que chocó con una restricción. Queda
  solo el tipo de la excepción.
* Los valores de las consultas SQL: el texto sale con los parámetros sin
  reemplazar, porque todas las consultas usan parámetros ligados.

Tampoco se acepta ni se propaga el contexto de traza (`traceparent`): un
pedido de afuera no decide qué se muestrea, y las fuentes externas no reciben
identificadores de Rinde.
"""

import os
from collections.abc import Callable, Mapping, Sequence
from typing import Final

import httpx
from fastapi import FastAPI
from opentelemetry.context import Context
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor
from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor
from opentelemetry.propagate import set_global_textmap
from opentelemetry.propagators.textmap import (
    CarrierT,
    Getter,
    Setter,
    TextMapPropagator,
    default_getter,
    default_setter,
)
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import Event, ReadableSpan, SpanProcessor, TracerProvider
from opentelemetry.sdk.trace.export import (
    BatchSpanProcessor,
    SpanExporter,
    SpanExportResult,
)
from opentelemetry.trace import Status
from opentelemetry.util.types import AttributeValue
from sqlalchemy.ext.asyncio import AsyncEngine

SERVICE_NAME: Final = "rinde-api"

ALLOWED_ATTRIBUTES: Final = frozenset(
    {
        # Pedido que recibe la API: la ruta es la plantilla (`/cuentas/{account_id}`).
        "http.request.method",
        "http.route",
        "http.response.status_code",
        "error.type",
        "url.scheme",
        "network.protocol.version",
        # Llamada a una fuente externa o a la base: solo a qué host, nunca la URL.
        "server.address",
        "server.port",
        # Consulta a la base: el texto con los parámetros sin reemplazar.
        "db.system.name",
        "db.operation.name",
        "db.query.text",
    }
)
"""Lista blanca de atributos, con los nombres estables de las convenciones semánticas."""

ALLOWED_EVENT_ATTRIBUTES: Final = frozenset({"exception.type"})
"""De una excepción solo sale el tipo: el mensaje puede traer datos."""

EXCLUDED_URLS: Final = "api/health"
"""Los chequeos de salud de Render llegan cada pocos segundos y no dicen nada."""

_SEMCONV_OPT_IN: Final = "OTEL_SEMCONV_STABILITY_OPT_IN"


class NoPropagation(TextMapPropagator):
    """No lee ni escribe contexto de traza en las cabeceras.

    Rinde es el borde: cada pedido que llega empieza una traza nueva, y las
    llamadas a fuentes externas salen sin `traceparent`.
    """

    def extract(
        self,
        carrier: CarrierT,
        context: Context | None = None,
        getter: Getter[CarrierT] = default_getter,
    ) -> Context:
        return context if context is not None else Context()

    def inject(
        self,
        carrier: CarrierT,
        context: Context | None = None,
        setter: Setter[CarrierT] = default_setter,
    ) -> None:
        return

    @property
    def fields(self) -> set[str]:
        return set()


class AllowlistSpanExporter(SpanExporter):
    """Envuelve al exportador real y le pasa copias de cada tramo con solo lo permitido."""

    def __init__(self, exporter: SpanExporter) -> None:
        self._exporter = exporter

    def export(self, spans: Sequence[ReadableSpan]) -> SpanExportResult:
        return self._exporter.export([_sanitize(span) for span in spans])

    def shutdown(self) -> None:
        self._exporter.shutdown()

    def force_flush(self, timeout_millis: int = 30_000) -> bool:
        return self._exporter.force_flush(timeout_millis)


class Tracing:
    """Arma el proveedor de trazas y engancha la API, la base y el cliente HTTP.

    Se pasa el proveedor a cada instrumentador en lugar de registrarlo como
    global: así cada aplicación (y cada test) tiene el suyo.
    """

    def __init__(
        self,
        exporter: SpanExporter,
        *,
        version: str,
        environment: str,
        processor: Callable[[SpanExporter], SpanProcessor] = BatchSpanProcessor,
    ) -> None:
        # Los instrumentadores leen esta variable una sola vez por proceso.
        # Sin ella usan los nombres viejos, que la lista blanca no reconoce:
        # el tramo saldría sin atributos, nunca con uno de más.
        os.environ.setdefault(_SEMCONV_OPT_IN, "http,database")
        set_global_textmap(NoPropagation())
        self._provider = TracerProvider(
            resource=Resource.create(
                {
                    "service.name": SERVICE_NAME,
                    "service.version": version,
                    "deployment.environment.name": environment,
                }
            )
        )
        self._provider.add_span_processor(processor(AllowlistSpanExporter(exporter)))
        self._engine_instrumented = False

    @property
    def provider(self) -> TracerProvider:
        return self._provider

    def instrument_app(self, app: FastAPI) -> None:
        FastAPIInstrumentor.instrument_app(
            app,
            tracer_provider=self._provider,
            excluded_urls=EXCLUDED_URLS,
            # Un tramo por cada mensaje ASGI solo agrega ruido y volumen.
            exclude_spans=["receive", "send"],
        )

    def instrument_engine(self, engine: AsyncEngine) -> None:
        SQLAlchemyInstrumentor().instrument(
            engine=engine.sync_engine, tracer_provider=self._provider
        )
        self._engine_instrumented = True

    def instrument_client(self, client: httpx.AsyncClient) -> None:
        HTTPXClientInstrumentor.instrument_client(client, tracer_provider=self._provider)

    def shutdown(self) -> None:
        """Manda lo que quedó en la cola y suelta los enganches de la base."""
        if self._engine_instrumented:
            SQLAlchemyInstrumentor().uninstrument()
            self._engine_instrumented = False
        self._provider.shutdown()


def otlp_tracing(endpoint: str, *, version: str, environment: str) -> Tracing:
    """Exporta por OTLP sobre HTTP al destino ya validado por la configuración.

    El destino se pasa explícito: la configuración también lo lee de `.env`,
    y el exportador, solo del entorno. Con el destino genérico, la ruta de
    las trazas es `/v1/traces`, como hace el exportador con la variable.

    Las credenciales sí las lee el exportador de `OTEL_EXPORTER_OTLP_HEADERS`:
    el token no pasa por la configuración de Rinde. Trae su propio tiempo
    límite y reintentos; si el servicio no responde, las trazas se pierden y
    la API sigue igual.
    """
    exporter = OTLPSpanExporter(endpoint=f"{endpoint.rstrip('/')}/v1/traces")
    return Tracing(exporter, version=version, environment=environment)


def _sanitize(span: ReadableSpan) -> ReadableSpan:
    return ReadableSpan(
        name=span.name,
        context=span.context,
        parent=span.parent,
        resource=span.resource,
        attributes=_allowed(span.attributes, ALLOWED_ATTRIBUTES),
        events=[
            Event(
                event.name,
                _allowed(event.attributes, ALLOWED_EVENT_ATTRIBUTES),
                timestamp=event.timestamp,
            )
            for event in span.events
        ],
        kind=span.kind,
        status=Status(span.status.status_code),
        start_time=span.start_time,
        end_time=span.end_time,
        instrumentation_scope=span.instrumentation_scope,
    )


def _allowed(
    attributes: Mapping[str, AttributeValue] | None, allowed: frozenset[str]
) -> dict[str, AttributeValue]:
    return {key: value for key, value in (attributes or {}).items() if key in allowed}
