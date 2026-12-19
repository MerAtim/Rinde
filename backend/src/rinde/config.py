"""Configuración de la aplicación, leída de variables de entorno con prefijo RINDE_."""

import base64
import re
from functools import lru_cache
from typing import Literal, Self
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_DATABASE_DRIVER = "postgresql+psycopg://"
_MIN_ORIGIN_SECRET_LENGTH = 32
_TWO_FACTOR_KEY_BYTES = 32
# 32 bytes son 43 caracteres de Base64 URL, más un "=" de relleno opcional.
_TWO_FACTOR_KEY_PATTERN = re.compile(r"[A-Za-z0-9_-]{43}=?")


class Settings(BaseSettings):
    """Parámetros de ejecución. Los secretos son SecretStr: nunca aparecen en logs ni en repr."""

    # Por nombre además de por alias: los tests arman la configuración en código.
    model_config = SettingsConfigDict(
        env_prefix="RINDE_", env_file=".env", extra="ignore", validate_by_name=True
    )

    environment: Literal["development", "test", "production"] = "development"
    database_url: SecretStr
    # Commit desplegado; lo fija la imagen de producción. Permite verificar qué versión corre.
    version: str = "dev"
    # Sesiones (ADR-0007). La cookie lleva Secure salvo en Docker local por HTTP.
    session_ttl_days: int = Field(default=30, ge=1, le=90)
    session_cookie_secure: bool = True
    pwned_passwords_url: str = "https://api.pwnedpasswords.com/range/"
    # Fuentes de cotizaciones (ADR-0016). Configurables para apuntarlas a un doble en pruebas.
    dolarapi_url: str = "https://dolarapi.com"
    argentinadatos_url: str = "https://api.argentinadatos.com"
    criptoya_url: str = "https://criptoya.com"
    # Precio del Bitcoin (ADR-0029).
    kraken_url: str = "https://api.kraken.com"
    bitstamp_url: str = "https://www.bitstamp.net"
    # IPC del INDEC para los pesos constantes (ADR-0025).
    datos_gob_ar_url: str = "https://apis.datos.gob.ar"
    # Secreto que manda el Worker de Cloudflare (ADR-0032). Varios separados por
    # coma, para rotarlo sin corte. Obligatorio en producción.
    origin_secret: SecretStr | None = None
    # Clave de AES-256-GCM que cifra los secretos de la verificación en dos
    # pasos (ADR-0038): 32 bytes en Base64 URL. Obligatoria en producción;
    # sin ella, fuera de producción, la verificación en dos pasos no está.
    two_factor_key: SecretStr | None = None
    # Destino OTLP de las trazas (ADR-0042). Es la variable estándar de
    # OpenTelemetry, sin el prefijo RINDE_: el exportador la lee por su cuenta,
    # junto con OTEL_EXPORTER_OTLP_HEADERS, que lleva el token. Sin ella no se
    # arma nada: las trazas están apagadas por omisión.
    otlp_endpoint: str | None = Field(default=None, validation_alias="OTEL_EXPORTER_OTLP_ENDPOINT")

    @field_validator("database_url")
    @classmethod
    def _require_psycopg_driver(cls, value: SecretStr) -> SecretStr:
        return _require_psycopg_driver(value, "RINDE_DATABASE_URL")

    @field_validator("origin_secret")
    @classmethod
    def _require_strong_origin_secrets(cls, value: SecretStr | None) -> SecretStr | None:
        if value is not None and any(
            len(secret) < _MIN_ORIGIN_SECRET_LENGTH for secret in _split(value)
        ):
            msg = (
                "Cada secreto de RINDE_ORIGIN_SECRET necesita "
                f"{_MIN_ORIGIN_SECRET_LENGTH} caracteres o más"
            )
            raise ValueError(msg)
        return value

    @field_validator("two_factor_key")
    @classmethod
    def _require_valid_two_factor_key(cls, value: SecretStr | None) -> SecretStr | None:
        if value is not None:
            _decode_key(value)
        return value

    @field_validator("otlp_endpoint")
    @classmethod
    def _require_clean_otlp_endpoint(cls, value: str | None) -> str | None:
        # El token va en OTEL_EXPORTER_OTLP_HEADERS, que no se imprime. Si
        # viajara en la URL, aparecería en cualquier error que la cite.
        if value is not None and _has_credentials(value):
            msg = (
                "OTEL_EXPORTER_OTLP_ENDPOINT no lleva credenciales: "
                "van en OTEL_EXPORTER_OTLP_HEADERS"
            )
            raise ValueError(msg)
        return value

    @model_validator(mode="after")
    def _require_https_otlp_in_production(self) -> Self:
        # Las trazas salen a un tercero: en producción, solo cifradas.
        if (
            self.is_production
            and self.otlp_endpoint is not None
            and urlsplit(self.otlp_endpoint).scheme != "https"
        ):
            msg = "En producción OTEL_EXPORTER_OTLP_ENDPOINT tiene que ser https (ADR-0042)"
            raise ValueError(msg)
        return self

    @model_validator(mode="after")
    def _require_origin_secret_in_production(self) -> Self:
        # Seguro por defecto: sin el secreto, la API de producción quedaría
        # abierta a quien la llame directo, así que no arranca.
        if self.is_production and self.origin_secret is None:
            msg = "En producción hace falta RINDE_ORIGIN_SECRET (ADR-0032)"
            raise ValueError(msg)
        return self

    @model_validator(mode="after")
    def _require_two_factor_key_in_production(self) -> Self:
        # Sin la clave, quien activó la verificación en dos pasos no podría
        # entrar: mejor que la API no arranque y el error se vea en el despliegue.
        if self.is_production and self.two_factor_key is None:
            msg = "En producción hace falta RINDE_TWO_FACTOR_KEY (ADR-0038)"
            raise ValueError(msg)
        return self

    @property
    def is_production(self) -> bool:
        return self.environment == "production"

    @property
    def origin_secrets(self) -> tuple[str, ...]:
        return _split(self.origin_secret) if self.origin_secret is not None else ()

    @property
    def two_factor_key_bytes(self) -> bytes | None:
        return _decode_key(self.two_factor_key) if self.two_factor_key is not None else None


class MigrationSettings(BaseSettings):
    """Conexión con el rol dueño del esquema, que cambia tablas y da permisos (ADR-0037).

    La usan solo Alembic y `rinde.database_access`. La API no la lee: corre con
    `RINDE_DATABASE_URL`, un rol que solo lee y escribe filas. Sin esta variable,
    las migraciones no arrancan; no toman la de la API en su lugar.
    """

    model_config = SettingsConfigDict(env_prefix="RINDE_", env_file=".env", extra="ignore")

    migrations_database_url: SecretStr

    @field_validator("migrations_database_url")
    @classmethod
    def _require_psycopg_driver(cls, value: SecretStr) -> SecretStr:
        return _require_psycopg_driver(value, "RINDE_MIGRATIONS_DATABASE_URL")


def _require_psycopg_driver(value: SecretStr, variable: str) -> SecretStr:
    if not value.get_secret_value().startswith(_DATABASE_DRIVER):
        msg = f"{variable} debe usar el driver {_DATABASE_DRIVER}"
        raise ValueError(msg)
    return value


def _decode_key(value: SecretStr) -> bytes:
    """Base64 URL, con o sin relleno: lo que imprime `secrets.token_urlsafe(32)`.

    Se valida la forma antes de decodificar: el decodificador de Python
    descarta en silencio los caracteres que no reconoce, y una clave mal
    copiada tiene que ser un error, no otra clave.
    """
    encoded = value.get_secret_value().strip()
    if not _TWO_FACTOR_KEY_PATTERN.fullmatch(encoded):
        msg = (
            f"RINDE_TWO_FACTOR_KEY tiene que ser {_TWO_FACTOR_KEY_BYTES} bytes en Base64 URL; "
            'se genera con: python -c "import secrets; print(secrets.token_urlsafe(32))"'
        )
        raise ValueError(msg)
    return base64.urlsafe_b64decode(encoded.rstrip("=") + "=")


def _has_credentials(url: str) -> bool:
    parts = urlsplit(url)
    return parts.username is not None or parts.password is not None


def _split(value: SecretStr) -> tuple[str, ...]:
    return tuple(secret.strip() for secret in value.get_secret_value().split(","))


@lru_cache
def get_settings() -> Settings:
    """Configuración única del proceso, tomada del entorno."""
    return Settings()
