"""Casos de uso de la verificación en dos pasos con TOTP (ADR-0038).

Activarla lleva dos pedidos: el primero genera el secreto y lo devuelve para
el QR; el segundo lo confirma con un código de la app. Hasta que se confirma,
el secreto queda aparte y no cambia cómo se entra: así nadie queda afuera de
su cuenta por un QR mal escaneado.
"""

from dataclasses import dataclass
from uuid import UUID

from rinde.auth.application.dependencies import AuthDependencies
from rinde.auth.application.ports import SecurityEvent
from rinde.auth.application.sessions import (
    ensure_attempts_allowed,
    hash_token,
    reauthenticate,
    record_rejected_secret,
)
from rinde.auth.domain.errors import (
    NotAuthenticatedError,
    TwoFactorAlreadyEnabledError,
    TwoFactorCodeInvalidError,
    TwoFactorNotEnabledError,
    TwoFactorNotForDemoError,
    TwoFactorSetupMissingError,
)
from rinde.auth.domain.totp import (
    encode_secret,
    matching_step,
    normalize_code,
    provisioning_uri,
    time_step,
)
from rinde.auth.domain.user import User


@dataclass(frozen=True, slots=True)
class TwoFactorSetup:
    secret: str
    """En Base32, para tipearlo en la app si no se puede escanear el QR."""
    provisioning_uri: str
    """El contenido del QR."""


def owner_context(user_id: UUID) -> bytes:
    """Lo que ata el secreto cifrado a su cuenta (dato asociado de AES-GCM)."""
    return user_id.bytes


async def verify_code(
    deps: AuthDependencies, user: User, sealed_secret: bytes, code: str, client: str | None
) -> int:
    """Devuelve el paso del código si vale. Si no, lo cuenta como intento fallido.

    Los topes se revisan antes: un código de 6 dígitos se adivina probando, y
    un millón de combinaciones no aguantan sin límite. Comparte los topes del
    inicio de sesión, por cuenta y por origen. Un código mal escrito (letras,
    largo equivocado) no se cuenta: no prueba nada contra el secreto.
    """
    security_log = deps.services.security_log
    try:
        normalized = normalize_code(code)
    except TwoFactorCodeInvalidError:
        security_log.record(SecurityEvent.TWO_FACTOR_FAILED, user.id, client=client)
        raise
    await ensure_attempts_allowed(deps, user, client)
    secret = deps.services.cipher.open(sealed_secret, context=owner_context(user.id))
    try:
        return matching_step(
            secret,
            normalized,
            now_step=time_step(deps.services.clock.now()),
            last_used_step=user.totp_last_step,
        )
    except TwoFactorCodeInvalidError:
        await record_rejected_secret(deps, user, client)
        security_log.record(SecurityEvent.TWO_FACTOR_FAILED, user.id, client=client)
        raise


async def consume_code(deps: AuthDependencies, user: User, code: str, client: str | None) -> None:
    """Verifica el código de la verificación activa y lo marca como usado."""
    if user.totp_secret is None:
        raise TwoFactorNotEnabledError
    step = await verify_code(deps, user, user.totp_secret, code, client)
    # Otro pedido pudo usar el mismo código entre la lectura y acá: la base decide.
    if not await deps.users.claim_totp_step(user.id, step):
        await record_rejected_secret(deps, user, client)
        deps.services.security_log.record(SecurityEvent.TWO_FACTOR_FAILED, user.id, client=client)
        raise TwoFactorCodeInvalidError


async def _owner(deps: AuthDependencies, user_id: UUID) -> User:
    user = await deps.users.by_id(user_id)
    if user is None:
        raise NotAuthenticatedError
    if user.is_demo:
        raise TwoFactorNotForDemoError
    return user


class StartTwoFactorSetup:
    def __init__(self, deps: AuthDependencies) -> None:
        self._deps = deps

    async def execute(
        self, user_id: UUID, password: str, client: str | None = None
    ) -> TwoFactorSetup:
        """Pide la contraseña: con una sesión robada no se puede atar la cuenta a otro celular.

        Empezar de nuevo reemplaza el secreto pendiente anterior, que ya no sirve.
        """
        deps = self._deps
        user = await _owner(deps, user_id)
        if user.two_factor_enabled:
            raise TwoFactorAlreadyEnabledError
        await reauthenticate(deps, user, password, client)

        secret = deps.services.secrets.totp_secret()
        await deps.users.update_two_factor(
            user.id,
            secret=None,
            pending_secret=deps.services.cipher.seal(secret, context=owner_context(user.id)),
            last_step=None,
        )
        await deps.transaction.commit()
        return TwoFactorSetup(
            secret=encode_secret(secret),
            provisioning_uri=provisioning_uri(secret, user.username.value),
        )


class EnableTwoFactor:
    def __init__(self, deps: AuthDependencies) -> None:
        self._deps = deps

    async def execute(
        self, user_id: UUID, code: str, session_token: str, client: str | None = None
    ) -> None:
        """El código prueba que la app quedó bien configurada; recién ahí se activa.

        Se cierran las demás sesiones: se abrieron solo con la contraseña, y
        quien activa un segundo factor suele hacerlo porque desconfía de ella.
        """
        deps = self._deps
        user = await _owner(deps, user_id)
        if user.two_factor_enabled:
            raise TwoFactorAlreadyEnabledError
        if user.totp_pending_secret is None:
            raise TwoFactorSetupMissingError

        step = await verify_code(deps, user, user.totp_pending_secret, code, client)
        await deps.users.update_two_factor(
            user.id, secret=user.totp_pending_secret, pending_secret=None, last_step=step
        )
        await deps.sessions.delete_others_for_user(
            user.id, keep_token_hash=hash_token(session_token)
        )
        await deps.transaction.commit()
        deps.services.security_log.record(SecurityEvent.TWO_FACTOR_ENABLED, user.id, client=client)


class DisableTwoFactor:
    def __init__(self, deps: AuthDependencies) -> None:
        self._deps = deps

    async def execute(
        self, user_id: UUID, password: str, code: str, client: str | None = None
    ) -> None:
        """Pide los dos factores: apagarla es justo lo que querría quien robó la contraseña.

        Quien perdió el celular usa el código de recuperación, que también la apaga.
        """
        deps = self._deps
        user = await _owner(deps, user_id)
        if not user.two_factor_enabled:
            raise TwoFactorNotEnabledError
        await reauthenticate(deps, user, password, client)
        await consume_code(deps, user, code, client)

        await deps.users.update_two_factor(
            user.id, secret=None, pending_secret=None, last_step=None
        )
        await deps.transaction.commit()
        deps.services.security_log.record(SecurityEvent.TWO_FACTOR_DISABLED, user.id, client=client)
