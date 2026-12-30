"""Verificación en dos pasos por HTTP (ADR-0038)."""

from collections.abc import Iterator
from datetime import timedelta
from typing import Any

import pytest
from fastapi import status
from fastapi.testclient import TestClient

from rinde.auth.application.two_factor import MAX_DAILY_CODE_FAILURES
from rinde.auth.domain.totp import hotp, time_step
from rinde.config import Settings
from rinde.main import create_app
from tests.fakes import (
    RFC_6238_BASE32,
    TOTP_TEST_SECRET,
    FakeDatabaseProbe,
    InMemoryAuthUnitFactory,
)

CSRF = {"X-Requested-With": "rinde"}
PASSPHRASE = "mi gato come fideos los martes"
SETUP = "/api/auth/me/two-factor/setup"
ENABLE = "/api/auth/me/two-factor/enable"
DISABLE = "/api/auth/me/two-factor/disable"


@pytest.fixture
def auth() -> InMemoryAuthUnitFactory:
    return InMemoryAuthUnitFactory()


@pytest.fixture
def client(settings: Settings, auth: InMemoryAuthUnitFactory) -> Iterator[TestClient]:
    app = create_app(settings, database_probe=FakeDatabaseProbe(reachable=True), auth_factory=auth)
    with TestClient(app, base_url="https://testserver") as test_client:
        yield test_client


def _code(auth: InMemoryAuthUnitFactory) -> str:
    return hotp(TOTP_TEST_SECRET, time_step(auth.clock.now()))


def _login(client: TestClient, code: str | None = None) -> Any:
    body: dict[str, str] = {"username": "mechi", "password": PASSPHRASE}
    if code is not None:
        body["two_factor_code"] = code
    return client.post("/api/auth/login", json=body, headers=CSRF)


def _enable(client: TestClient, auth: InMemoryAuthUnitFactory) -> None:
    client.post(
        "/api/auth/register", json={"username": "mechi", "password": PASSPHRASE}, headers=CSRF
    )
    assert client.post(SETUP, json={"password": PASSPHRASE}, headers=CSRF).status_code == 200
    response = client.post(ENABLE, json={"code": _code(auth)}, headers=CSRF)
    assert response.status_code == status.HTTP_204_NO_CONTENT
    # El código de la activación ya se usó: el siguiente es el del paso que viene.
    auth.clock.advance(timedelta(seconds=30))


def test_setup_returns_the_qr_content_and_is_never_cached(client: TestClient) -> None:
    client.post(
        "/api/auth/register", json={"username": "mechi", "password": PASSPHRASE}, headers=CSRF
    )

    response = client.post(SETUP, json={"password": PASSPHRASE}, headers=CSRF)

    assert response.status_code == status.HTTP_200_OK
    assert response.headers["cache-control"] == "no-store"
    body = response.json()
    assert body["secret"] == RFC_6238_BASE32
    assert body["provisioning_uri"].startswith("otpauth://totp/Rinde:mechi?secret=")


def test_setup_with_the_wrong_password_is_rejected(client: TestClient) -> None:
    client.post(
        "/api/auth/register", json={"username": "mechi", "password": PASSPHRASE}, headers=CSRF
    )

    response = client.post(SETUP, json={"password": "otra frase bastante larga"}, headers=CSRF)

    assert response.status_code == status.HTTP_401_UNAUTHORIZED
    assert response.json() == {"code": "INVALID_CREDENTIALS"}


def test_enabling_without_a_setup_is_a_conflict(client: TestClient) -> None:
    client.post(
        "/api/auth/register", json={"username": "mechi", "password": PASSPHRASE}, headers=CSRF
    )

    response = client.post(ENABLE, json={"code": "123456"}, headers=CSRF)

    assert response.status_code == status.HTTP_409_CONFLICT
    assert response.json() == {"code": "TWO_FACTOR_SETUP_MISSING"}


def test_once_enabled_the_session_says_so_and_login_asks_for_the_code(
    client: TestClient, auth: InMemoryAuthUnitFactory
) -> None:
    _enable(client, auth)

    assert client.get("/api/auth/me").json()["two_factor_enabled"] is True
    client.post("/api/auth/logout", headers=CSRF)

    without_code = _login(client)
    assert without_code.status_code == status.HTTP_401_UNAUTHORIZED
    assert without_code.json() == {"code": "TWO_FACTOR_REQUIRED"}
    assert "set-cookie" not in without_code.headers

    wrong_code = _login(client, "000000" if _code(auth) != "000000" else "111111")
    assert wrong_code.status_code == status.HTTP_401_UNAUTHORIZED
    assert wrong_code.json() == {"code": "TWO_FACTOR_CODE_INVALID"}

    with_code = _login(client, _code(auth))
    assert with_code.status_code == status.HTTP_204_NO_CONTENT
    assert client.get("/api/auth/me").status_code == status.HTTP_200_OK


def test_the_daily_cap_answers_429_with_its_own_code(
    client: TestClient, auth: InMemoryAuthUnitFactory
) -> None:
    """ADR-0050. Con otro código que TOO_MANY_ATTEMPTS: la espera y la salida son otras."""
    _enable(client, auth)
    user_id = next(iter(auth.users.store))
    auth.two_factor_failures.failures = [(user_id, auth.clock.now())] * MAX_DAILY_CODE_FAILURES

    response = _login(client, _code(auth))

    assert response.status_code == status.HTTP_429_TOO_MANY_REQUESTS
    assert response.json() == {"code": "TWO_FACTOR_LOCKED"}
    assert response.headers["retry-after"] == str(24 * 60 * 60)
    assert "set-cookie" not in response.headers


def test_disabling_asks_for_the_password_and_a_code(
    client: TestClient, auth: InMemoryAuthUnitFactory
) -> None:
    _enable(client, auth)

    response = client.post(
        DISABLE, json={"password": PASSPHRASE, "code": _code(auth)}, headers=CSRF
    )

    assert response.status_code == status.HTTP_204_NO_CONTENT
    assert client.get("/api/auth/me").json()["two_factor_enabled"] is False


def test_a_demo_cannot_set_it_up(client: TestClient) -> None:
    client.post("/api/auth/demo", headers=CSRF)

    response = client.post(SETUP, json={"password": PASSPHRASE}, headers=CSRF)

    assert response.status_code == status.HTTP_409_CONFLICT
    assert response.json() == {"code": "TWO_FACTOR_NOT_FOR_DEMO"}


def test_without_the_encryption_key_it_answers_unavailable(
    client: TestClient, auth: InMemoryAuthUnitFactory
) -> None:
    client.post(
        "/api/auth/register", json={"username": "mechi", "password": PASSPHRASE}, headers=CSRF
    )
    auth.cipher.available = False

    response = client.post(SETUP, json={"password": PASSPHRASE}, headers=CSRF)

    assert response.status_code == status.HTTP_503_SERVICE_UNAVAILABLE
    assert response.json() == {"code": "TWO_FACTOR_UNAVAILABLE"}


@pytest.mark.parametrize(
    ("path", "body"),
    [
        (SETUP, {"password": PASSPHRASE, "extra": "x"}),
        (ENABLE, {"code": "1" * 17}),
        (DISABLE, {"password": PASSPHRASE}),
    ],
)
def test_bodies_are_validated_at_the_edge(
    client: TestClient, path: str, body: dict[str, str]
) -> None:
    client.post(
        "/api/auth/register", json={"username": "mechi", "password": PASSPHRASE}, headers=CSRF
    )

    assert client.post(path, json=body, headers=CSRF).status_code == (
        status.HTTP_422_UNPROCESSABLE_CONTENT
    )
