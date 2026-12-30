"""Errores de autenticación. Cada uno lleva un código estable que la API devuelve tal cual."""

from typing import ClassVar


class AuthError(Exception):
    code: ClassVar[str] = "AUTH_ERROR"


class UsernameInvalidError(AuthError):
    code = "USERNAME_INVALID"


class UsernameReservedError(AuthError):
    code = "USERNAME_RESERVED"


class UsernameTakenError(AuthError):
    code = "USERNAME_TAKEN"


class PasswordTooShortError(AuthError):
    code = "PASSWORD_TOO_SHORT"


class PasswordTooLongError(AuthError):
    code = "PASSWORD_TOO_LONG"


class PasswordContainsUsernameError(AuthError):
    code = "PASSWORD_CONTAINS_USERNAME"


class PasswordTooSimpleError(AuthError):
    code = "PASSWORD_TOO_SIMPLE"


class PasswordCompromisedError(AuthError):
    code = "PASSWORD_COMPROMISED"


class InvalidCredentialsError(AuthError):
    code = "INVALID_CREDENTIALS"


class InvalidRecoveryCodeError(AuthError):
    code = "RECOVERY_CODE_INVALID"


class NotAuthenticatedError(AuthError):
    code = "NOT_AUTHENTICATED"


class TooManyAttemptsError(AuthError):
    code = "TOO_MANY_ATTEMPTS"

    def __init__(self, retry_after_seconds: int) -> None:
        super().__init__(self.code)
        self.retry_after_seconds = retry_after_seconds


class TwoFactorRequiredError(AuthError):
    """La contraseña es correcta, pero la cuenta pide además el código (ADR-0038)."""

    code = "TWO_FACTOR_REQUIRED"


class TwoFactorCodeInvalidError(AuthError):
    code = "TWO_FACTOR_CODE_INVALID"


class TwoFactorLockedError(AuthError):
    """Demasiados códigos equivocados en un día: no se prueba ninguno más (ADR-0050)."""

    code = "TWO_FACTOR_LOCKED"

    def __init__(self, retry_after_seconds: int) -> None:
        super().__init__(self.code)
        self.retry_after_seconds = retry_after_seconds


class TwoFactorAlreadyEnabledError(AuthError):
    code = "TWO_FACTOR_ALREADY_ENABLED"


class TwoFactorNotEnabledError(AuthError):
    code = "TWO_FACTOR_NOT_ENABLED"


class TwoFactorSetupMissingError(AuthError):
    """Se quiso confirmar la activación sin haberla empezado."""

    code = "TWO_FACTOR_SETUP_MISSING"


class TwoFactorNotForDemoError(AuthError):
    """Una demo no tiene contraseña ni dura lo suficiente para un segundo factor (ADR-0028)."""

    code = "TWO_FACTOR_NOT_FOR_DEMO"


class TwoFactorUnavailableError(AuthError):
    """Falta la clave que cifra los secretos: es un problema del servicio, no de quien pide."""

    code = "TWO_FACTOR_UNAVAILABLE"


class DemoNotDeletableError(AuthError):
    """Una demo no tiene contraseña con la que confirmar, y se borra sola al vencer (ADR-0028)."""

    code = "DEMO_NOT_DELETABLE"


class DemoUnavailableError(AuthError):
    """Ya hay tantas demos como admite el servicio: no es culpa de quien pide."""

    code = "DEMO_UNAVAILABLE"

    def __init__(self, retry_after_seconds: int) -> None:
        super().__init__(self.code)
        self.retry_after_seconds = retry_after_seconds
