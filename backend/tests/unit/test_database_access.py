import pytest

from rinde.database_access import DatabaseAccessError, api_password, apply, main


def test_takes_the_password_from_the_api_url() -> None:
    url = "postgresql+psycopg://rinde_api:una%40clave@db:5432/rinde"

    assert api_password(url) == "una@clave"


def test_refuses_an_api_url_with_another_role() -> None:
    with pytest.raises(DatabaseAccessError, match="rinde_api"):
        api_password("postgresql+psycopg://rinde:clave@db:5432/rinde")


def test_refuses_an_api_url_without_password() -> None:
    with pytest.raises(DatabaseAccessError, match="contraseña"):
        api_password("postgresql+psycopg://rinde_api@db:5432/rinde")


def test_migrations_never_run_as_the_api_role() -> None:
    """Se corta antes de conectarse: no hay base que consultar."""
    with pytest.raises(DatabaseAccessError, match="migraciones"):
        apply("postgresql+psycopg://rinde_api:clave@db:5432/rinde")


def test_setting_the_password_needs_the_api_url(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("RINDE_DATABASE_URL", raising=False)

    with pytest.raises(SystemExit, match="RINDE_DATABASE_URL"):
        main(["--set-password"])


def test_a_refused_configuration_ends_with_its_reason(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(
        "RINDE_MIGRATIONS_DATABASE_URL", "postgresql+psycopg://rinde_api:clave@db:5432/rinde"
    )

    with pytest.raises(SystemExit, match="migraciones"):
        main([])
