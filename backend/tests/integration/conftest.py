import os
from ipaddress import IPv6Address, IPv6Network
from uuid import uuid4

import pytest

DOCUMENTATION_NETWORK = IPv6Network("2001:db8::/32")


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


@pytest.fixture
def client_address() -> str:
    """Una dirección de origen que ninguna corrida anterior usó.

    Los topes por dirección se guardan en la base una hora, y la base de tests
    sobrevive entre corridas. Sale del rango IPv6 para documentación (RFC 3849).
    Los topes cuentan por bloque /64 y en ese rango entran 2^32, así que una
    repetición es despreciable. En los rangos IPv4 de la RFC 5737 entran 254
    direcciones, y se repetían.
    """
    offset = uuid4().int % DOCUMENTATION_NETWORK.num_addresses
    return str(IPv6Address(int(DOCUMENTATION_NETWORK.network_address) + offset))
