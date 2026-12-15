import os

import pytest


def _required(variable: str) -> str:
    url = os.environ.get(variable)
    if url is None:
        if os.environ.get("CI"):
            pytest.fail(f"En CI los tests de integración requieren {variable}")
        pytest.skip(f"{variable} no está definida: se omite el test contra PostgreSQL")
    return url


@pytest.fixture
def database_url() -> str:
    """La conexión de la API: el rol rinde_api, que solo lee y escribe filas (ADR-0037)."""
    return _required("RINDE_DATABASE_URL")


@pytest.fixture
def migrations_database_url() -> str:
    """La conexión del rol dueño del esquema, el de las migraciones."""
    return _required("RINDE_MIGRATIONS_DATABASE_URL")
