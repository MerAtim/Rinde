import base64

import pytest
from pydantic import SecretStr, ValidationError

from rinde.config import MigrationSettings, Settings, get_settings

SECRET_URL = "postgresql+psycopg://rinde:super-secreta@localhost:5432/rinde"


def test_rejects_database_url_without_psycopg_driver() -> None:
    with pytest.raises(ValidationError, match="postgresql\\+psycopg://"):
        Settings(database_url=SecretStr("postgresql://rinde@localhost/rinde"))


def test_migrations_url_requires_psycopg_driver() -> None:
    with pytest.raises(ValidationError, match="RINDE_MIGRATIONS_DATABASE_URL"):
        MigrationSettings(migrations_database_url=SecretStr("postgresql://rinde@localhost/rinde"))


def test_migrations_never_fall_back_to_the_api_url(monkeypatch: pytest.MonkeyPatch) -> None:
    """ADR-0037: sin su propia conexión, las migraciones no arrancan."""
    monkeypatch.setenv("RINDE_DATABASE_URL", SECRET_URL)
    monkeypatch.delenv("RINDE_MIGRATIONS_DATABASE_URL", raising=False)

    with pytest.raises(ValidationError, match="migrations_database_url"):
        MigrationSettings(_env_file=None)


def test_database_url_never_appears_in_repr() -> None:
    settings = Settings(database_url=SecretStr(SECRET_URL))

    assert "super-secreta" not in repr(settings)
    assert "super-secreta" not in str(settings.model_dump())


ORIGIN_SECRET = "s" * 32
# 32 bytes en Base64 URL, como los imprime secrets.token_urlsafe(32).
TWO_FACTOR_KEY = "k" * 43


def test_reads_configuration_from_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RINDE_DATABASE_URL", SECRET_URL)
    monkeypatch.setenv("RINDE_ENVIRONMENT", "production")
    monkeypatch.setenv("RINDE_ORIGIN_SECRET", ORIGIN_SECRET)
    monkeypatch.setenv("RINDE_TWO_FACTOR_KEY", TWO_FACTOR_KEY)
    get_settings.cache_clear()

    settings = get_settings()

    assert settings.database_url.get_secret_value() == SECRET_URL
    assert settings.is_production
    get_settings.cache_clear()


def test_version_defaults_to_dev_and_reads_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    assert Settings(database_url=SecretStr(SECRET_URL)).version == "dev"

    monkeypatch.setenv("RINDE_VERSION", "abc123")

    assert Settings(database_url=SecretStr(SECRET_URL)).version == "abc123"


def test_production_does_not_start_without_origin_secret() -> None:
    with pytest.raises(ValidationError, match="RINDE_ORIGIN_SECRET"):
        Settings(database_url=SecretStr(SECRET_URL), environment="production")


def test_an_origin_secret_shorter_than_32_characters_is_rejected() -> None:
    with pytest.raises(ValidationError, match="32 caracteres"):
        Settings(
            database_url=SecretStr(SECRET_URL), origin_secret=SecretStr(f"{ORIGIN_SECRET},corto")
        )


def test_several_origin_secrets_separated_by_comma_for_rotation() -> None:
    settings = Settings(
        database_url=SecretStr(SECRET_URL), origin_secret=SecretStr(f"{ORIGIN_SECRET}, {'t' * 32}")
    )

    assert settings.origin_secrets == (ORIGIN_SECRET, "t" * 32)
    assert ORIGIN_SECRET not in repr(settings)


def test_production_does_not_start_without_two_factor_key() -> None:
    """ADR-0038: sin la clave, quien activó el segundo factor no podría entrar."""
    with pytest.raises(ValidationError, match="RINDE_TWO_FACTOR_KEY"):
        Settings(
            environment="production",
            database_url=SecretStr(SECRET_URL),
            origin_secret=SecretStr(ORIGIN_SECRET),
        )


def test_two_factor_key_is_optional_outside_production() -> None:
    assert Settings(database_url=SecretStr(SECRET_URL)).two_factor_key_bytes is None


def test_two_factor_key_decodes_to_32_bytes_with_or_without_padding() -> None:
    key = bytes(range(32))
    encoded = base64.urlsafe_b64encode(key).decode()

    for value in (encoded, encoded.rstrip("=")):
        settings = Settings(database_url=SecretStr(SECRET_URL), two_factor_key=SecretStr(value))
        assert settings.two_factor_key_bytes == key


# Un carácter inválido en medio de 43 válidos: con la decodificación laxa se
# descartaría y la clave seguiría teniendo 32 bytes.
@pytest.mark.parametrize(
    "value", ["corta", "k" * 21 + "!" + "k" * 22, "k" * 21 + "+" + "k" * 21, "k" * 60]
)
def test_rejects_a_two_factor_key_that_is_not_32_bytes(value: str) -> None:
    with pytest.raises(ValidationError, match="token_urlsafe"):
        Settings(database_url=SecretStr(SECRET_URL), two_factor_key=SecretStr(value))


def test_two_factor_key_never_appears_in_repr() -> None:
    settings = Settings(
        database_url=SecretStr(SECRET_URL), two_factor_key=SecretStr(TWO_FACTOR_KEY)
    )

    assert TWO_FACTOR_KEY not in repr(settings)


def test_otlp_endpoint_reads_the_standard_variable(monkeypatch: pytest.MonkeyPatch) -> None:
    """ADR-0042: la misma variable que lee el exportador, sin el prefijo RINDE_."""
    monkeypatch.delenv("OTEL_EXPORTER_OTLP_ENDPOINT", raising=False)
    assert Settings(database_url=SecretStr(SECRET_URL)).otlp_endpoint is None

    monkeypatch.setenv("OTEL_EXPORTER_OTLP_ENDPOINT", "https://otlp.example.com/otlp")

    settings = Settings(database_url=SecretStr(SECRET_URL))
    assert settings.otlp_endpoint == "https://otlp.example.com/otlp"


def test_otlp_endpoint_rejects_credentials_in_the_url() -> None:
    with pytest.raises(ValidationError, match="OTEL_EXPORTER_OTLP_HEADERS"):
        Settings(
            database_url=SecretStr(SECRET_URL),
            otlp_endpoint="https://123:token@otlp.example.com/otlp",
        )


def test_production_requires_https_otlp_endpoint() -> None:
    production = {
        "database_url": SecretStr(SECRET_URL),
        "environment": "production",
        "origin_secret": SecretStr(ORIGIN_SECRET),
        "two_factor_key": SecretStr(TWO_FACTOR_KEY),
    }
    with pytest.raises(ValidationError, match="https"):
        Settings(**production, otlp_endpoint="http://otlp.example.com/otlp")  # type: ignore[arg-type]

    settings = Settings(**production, otlp_endpoint="https://otlp.example.com/otlp")  # type: ignore[arg-type]
    assert settings.otlp_endpoint == "https://otlp.example.com/otlp"


def test_development_accepts_a_local_otlp_collector() -> None:
    settings = Settings(database_url=SecretStr(SECRET_URL), otlp_endpoint="http://localhost:4318")

    assert settings.otlp_endpoint == "http://localhost:4318"
