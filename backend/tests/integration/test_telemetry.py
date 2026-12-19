import pytest
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from sqlalchemy import bindparam, select
from sqlalchemy.ext.asyncio import create_async_engine

from rinde.shared.infrastructure.telemetry import Tracing

pytestmark = pytest.mark.anyio

PRIVATE_VALUE = "valor-que-no-sale"


@pytest.mark.integration
async def test_query_span_carries_the_statement_without_its_values(database_url: str) -> None:
    exported = InMemorySpanExporter()
    tracing = Tracing(exported, version="test", environment="test", processor=SimpleSpanProcessor)
    engine = create_async_engine(database_url)
    tracing.instrument_engine(engine)
    try:
        async with engine.connect() as connection:
            await connection.execute(select(bindparam("secret", PRIVATE_VALUE)))
    finally:
        await engine.dispose()
        tracing.shutdown()

    (query,) = [s for s in exported.get_finished_spans() if s.name.startswith("SELECT")]
    attributes = dict(query.attributes or {})
    assert attributes["db.system.name"] == "postgresql"
    assert "%(secret)s" in str(attributes["db.query.text"])
    assert PRIVATE_VALUE not in str(attributes)
    assert set(attributes) <= {
        "db.system.name",
        "db.operation.name",
        "db.query.text",
        "server.address",
        "server.port",
    }
    assert "solo_para_tests" not in str(attributes)
