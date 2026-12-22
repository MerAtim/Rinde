"""La aplicación cierra sus conexiones aunque se detenga por un error.

Si el cierre del ciclo de vida no corre, la conexión a PostgreSQL queda abierta
hasta que el recolector de basura la encuentra, en cualquier momento posterior.
Con los avisos convertidos en errores, ese ResourceWarning hacía fallar un test
cualquiera que estuviera corriendo en ese instante, y no al que lo causó.
"""

import gc
import warnings

import httpx
import pytest
from fastapi import FastAPI
from pydantic import SecretStr

from rinde.config import Settings
from rinde.main import create_app

pytestmark = [pytest.mark.anyio, pytest.mark.integration]


class _StopError(Exception):
    """Un error cualquiera a mitad de camino, como una aserción que falla."""


async def _stop_midway(app: FastAPI) -> None:
    transport = httpx.ASGITransport(app=app)
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(transport=transport, base_url="https://testserver") as client,
    ):
        # El chequeo de disponibilidad abre una conexión real a la base.
        response = await client.get("/api/health/ready")
        assert response.status_code == httpx.codes.OK, response.text
        raise _StopError


async def test_the_database_connection_is_closed_even_if_the_app_stops_with_an_error(
    database_url: str,
) -> None:
    app = create_app(Settings(environment="test", database_url=SecretStr(database_url)))

    with pytest.raises(_StopError):
        await _stop_midway(app)

    # Sin referencias a la aplicación, el recolector encuentra lo que quedó
    # abierto, y el aviso queda registrado acá y no en otro test.
    del app
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        gc.collect()
    assert [w.message for w in caught if issubclass(w.category, ResourceWarning)] == []
