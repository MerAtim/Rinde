"""Caso de uso: recuperar la cuenta con el código, elegir otra contraseña y rotar el código."""

from dataclasses import dataclass

from rinde.auth.application.dependencies import AuthDependencies
from rinde.auth.application.ports import ClientAction, SecurityDetail, SecurityEvent
from rinde.auth.application.rate_limits import ensure_client_under_limit, record_client_action
from rinde.auth.application.sessions import (
    SessionIssuer,
    ensure_not_locked,
    known_account,
    record_failure,
)
from rinde.auth.domain.errors import (
    InvalidRecoveryCodeError,
    PasswordCompromisedError,
    UsernameInvalidError,
    UsernameReservedError,
)
from rinde.auth.domain.password_policy import check_password_policy
from rinde.auth.domain.recovery_code import format_recovery_code, normalize_recovery_code
from rinde.auth.domain.username import Username


@dataclass(frozen=True, slots=True)
class Recovery:
    recovery_code: str
    """Código nuevo: el anterior deja de servir."""
    session_token: str


class RecoverAccount:
    def __init__(self, deps: AuthDependencies, issuer: SessionIssuer) -> None:
        self._deps = deps
        self._issuer = issuer

    async def execute(
        self, raw_username: str, raw_code: str, new_password: str, client: str | None = None
    ) -> Recovery:
        deps = self._deps
        services = deps.services
        hasher = services.hasher
        security_log = services.security_log

        try:
            username = Username.parse(raw_username)
        except UsernameInvalidError, UsernameReservedError:
            security_log.record(SecurityEvent.PASSWORD_CHANGE_FAILED, client=client)
            raise InvalidRecoveryCodeError from None
        # Como en el inicio de sesión: se busca siempre, para que el bloqueo
        # quede registrado con la cuenta, sin cambiar el tiempo de respuesta.
        user = await deps.users.by_username(username)
        await ensure_not_locked(deps, username, user, client)
        await ensure_client_under_limit(deps, ClientAction.LOGIN_FAILURE, client)
        normalized = check_password_policy(new_password, username)
        try:
            code = normalize_recovery_code(raw_code)
        except InvalidRecoveryCodeError:
            security_log.record(
                SecurityEvent.PASSWORD_CHANGE_FAILED, *known_account(user), client=client
            )
            raise

        secret_hash = user.recovery_code_hash if user else hasher.dummy_hash
        valid = await hasher.verify(secret_hash, code)
        if user is None or not valid:
            await record_client_action(deps, ClientAction.LOGIN_FAILURE, client)
            await record_failure(deps, username)
            security_log.record(
                SecurityEvent.PASSWORD_CHANGE_FAILED, *known_account(user), client=client
            )
            raise InvalidRecoveryCodeError
        if await services.breaches.is_compromised(normalized):
            raise PasswordCompromisedError

        new_symbols = services.secrets.recovery_code()
        await deps.users.update_credentials(
            user.id,
            password_hash=await hasher.hash(normalized),
            recovery_code_hash=await hasher.hash(new_symbols),
        )
        # El código de recuperación es el respaldo del segundo factor: quien lo
        # usa puede haber perdido el celular. Apagar la verificación no le da
        # nada a un atacante que ya tiene el código, porque con él cambia la
        # contraseña igual (ADR-0038). Se puede volver a activar enseguida.
        had_two_factor = user.two_factor_enabled
        if had_two_factor or user.totp_pending_secret is not None:
            await deps.users.update_two_factor(
                user.id, secret=None, pending_secret=None, last_step=None
            )
        # Las fallas eran contra un secreto que ya no existe (ADR-0050).
        await deps.two_factor_failures.clear(user.id)
        # La cuenta pudo estar comprometida: se cierran todas las sesiones abiertas.
        await deps.sessions.delete_all_for_user(user.id)
        await deps.failed_attempts.clear(username)
        token = await self._issuer.issue(user.id)
        await deps.transaction.commit()
        security_log.record(SecurityEvent.PASSWORD_CHANGED, user.id, client=client)
        if had_two_factor:
            security_log.record(
                SecurityEvent.TWO_FACTOR_DISABLED, user.id, SecurityDetail.RECOVERY, client=client
            )
        return Recovery(recovery_code=format_recovery_code(new_symbols), session_token=token)
