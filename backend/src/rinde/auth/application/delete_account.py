"""Caso de uso: borrar la cuenta propia con todos sus datos (ADR-0034).

La Ley 25.326 (art. 16) da derecho a pedir la supresión de los datos propios.
Se borra en el momento, sin período de gracia: la persona lo confirma con su
contraseña, como pide OWASP ASVS para una operación sensible, y así una sesión
olvidada abierta no alcanza para borrar la cuenta de otro.
"""

from uuid import UUID

from rinde.auth.application.dependencies import AuthDependencies
from rinde.auth.application.ports import SecurityEvent
from rinde.auth.application.sessions import reauthenticate
from rinde.auth.domain.errors import DemoNotDeletableError, NotAuthenticatedError


class DeleteAccount:
    def __init__(self, deps: AuthDependencies) -> None:
        self._deps = deps

    async def execute(self, user_id: UUID, password: str, client: str | None = None) -> None:
        deps = self._deps

        user = await deps.users.by_id(user_id)
        if user is None:
            raise NotAuthenticatedError
        if user.is_demo:
            raise DemoNotDeletableError
        await reauthenticate(deps, user, password, client)

        # La base borra las sesiones en cascada; se borran también acá para que
        # el caso de uso no dependa de cómo guarde los datos cada repositorio.
        await deps.sessions.delete_all_for_user(user.id)
        await deps.users.delete(user.id, at=deps.services.clock.now())
        # Los intentos fallidos guardan el nombre: también es un dato de la persona.
        await deps.failed_attempts.clear(user.username)
        await deps.transaction.commit()
        # Quién borró y a quién: es la misma cuenta, pero el vocabulario pide los dos.
        deps.services.security_log.record(
            SecurityEvent.USER_DELETED, user.id, user.id, client=client
        )
