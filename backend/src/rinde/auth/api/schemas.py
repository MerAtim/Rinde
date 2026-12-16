"""Esquemas de entrada y salida.

La política real vive en el dominio: acá solo se acota el tamaño de la entrada.
"""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, SecretStr


class Credentials(BaseModel):
    model_config = ConfigDict(extra="forbid")

    username: str = Field(min_length=1, max_length=64)
    password: SecretStr = Field(min_length=1, max_length=512)


class LoginRequest(Credentials):
    two_factor_code: SecretStr | None = Field(
        default=None,
        min_length=1,
        max_length=16,
        description="Solo si la cuenta tiene activa la verificación en dos pasos.",
    )


class RecoverRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    username: str = Field(min_length=1, max_length=64)
    recovery_code: SecretStr = Field(min_length=1, max_length=64)
    new_password: SecretStr = Field(min_length=1, max_length=512)


class DeleteAccountRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    password: SecretStr = Field(min_length=1, max_length=512)


class TwoFactorSetupRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    password: SecretStr = Field(min_length=1, max_length=512)


class TwoFactorCodeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: SecretStr = Field(min_length=1, max_length=16)


class TwoFactorDisableRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    password: SecretStr = Field(min_length=1, max_length=512)
    code: SecretStr = Field(min_length=1, max_length=16)


class TwoFactorSetupResponse(BaseModel):
    secret: str = Field(description="En Base32, para cargarlo a mano si no se puede escanear.")
    provisioning_uri: str = Field(description="El contenido del QR (otpauth://).")


class RegisterResponse(BaseModel):
    username: str
    recovery_code: str


class RecoverResponse(BaseModel):
    recovery_code: str


class DemoResponse(BaseModel):
    username: str
    demo_expires_at: datetime


class MeResponse(BaseModel):
    username: str
    demo_expires_at: datetime | None = Field(
        description="Solo en una cuenta demo: cuándo se borra con todo lo suyo."
    )
    two_factor_enabled: bool
