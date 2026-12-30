"""Límites por dirección de origen.

El límite por cuenta (NIST SP 800-63B-4) no ve el rociado de contraseñas: el
ataque prueba una contraseña común contra miles de cuentas, así que cada cuenta
falla una sola vez y ninguna llega a su tope. Lo que esos intentos comparten es
el origen, y eso es lo que cuentan estos límites.

Los topes son más altos que el de cada cuenta a propósito: detrás de una misma
dirección puede haber muchas personas (una oficina, la red de un celular).

En IPv6 se cuenta por bloque /64 y no por dirección: es lo mínimo que recibe una
conexión (RFC 6177, RFC 7421), y quien lo tiene puede usar una dirección nueva
en cada pedido. Hay proveedores que entregan bloques más grandes (/56 o /48), y
con uno de esos todavía se puede rotar; agrupar más juntaría a personas de
conexiones distintas. El límite por cuenta no depende de esto.
"""

from datetime import timedelta
from ipaddress import IPv4Address, IPv6Network, ip_address

from rinde.auth.application.dependencies import AuthDependencies
from rinde.auth.application.ports import ClientAction, SecurityEvent
from rinde.auth.domain.errors import TooManyAttemptsError

MAX_FAILURES_PER_CLIENT = 30
FAILURE_WINDOW = timedelta(minutes=15)

MAX_REGISTRATIONS_PER_CLIENT = 5
REGISTRATION_WINDOW = timedelta(hours=1)

# Una demo escribe unos cincuenta movimientos sin autenticación (ADR-0028).
MAX_DEMOS_PER_CLIENT = 3
DEMO_WINDOW = timedelta(hours=1)

# Más allá de la ventana más larga, una fila ya no cuenta para nada.
RETENTION = max(FAILURE_WINDOW, REGISTRATION_WINDOW, DEMO_WINDOW)

IPV6_BLOCK_BITS = 64

_LIMITS = {
    ClientAction.LOGIN_FAILURE: (MAX_FAILURES_PER_CLIENT, FAILURE_WINDOW),
    ClientAction.REGISTRATION: (MAX_REGISTRATIONS_PER_CLIENT, REGISTRATION_WINDOW),
    ClientAction.DEMO: (MAX_DEMOS_PER_CLIENT, DEMO_WINDOW),
}


def _origin(client: str) -> str:
    """A quién se le cuenta: la dirección IPv4, o el bloque /64 de la IPv6.

    Una IPv4 escrita como IPv6 (`::ffff:203.0.113.7`) se cuenta como IPv4. Todas
    comparten el mismo /64, y agruparlas dejaría a una bloquear a las demás.
    """
    address = ip_address(client)
    if isinstance(address, IPv4Address):
        return str(address)
    if address.ipv4_mapped is not None:
        return str(address.ipv4_mapped)
    return str(IPv6Network((int(address), IPV6_BLOCK_BITS), strict=False))


async def ensure_client_under_limit(
    deps: AuthDependencies, action: ClientAction, client: str | None
) -> None:
    """Falla abierto si no se conoce el origen.

    Sin dirección no hay a quién contarle los intentos, y meterlos todos en una
    misma bolsa dejaría a cualquiera bloquear a todos los demás. El límite por
    cuenta sigue en pie de todos modos.
    """
    if client is None:
        return
    limit, window = _LIMITS[action]
    since = deps.services.clock.now() - window
    if await deps.client_activity.count_since(action, _origin(client), since) >= limit:
        deps.services.security_log.record(
            SecurityEvent.RATE_LIMIT_EXCEEDED, action, limit, client=client
        )
        raise TooManyAttemptsError(retry_after_seconds=int(window.total_seconds()))


async def record_client_action(
    deps: AuthDependencies, action: ClientAction, client: str | None
) -> None:
    """Registra la acción y aprovecha el paso para limpiar lo que ya venció.

    La limpieza va acá y no en una tarea programada porque el plan gratuito de
    Render no tiene programador de tareas. Como se limpia en cada escritura, la
    tabla no crece y los datos de origen no se guardan más de lo necesario.
    """
    if client is None:
        return
    now = deps.services.clock.now()
    await deps.client_activity.record(action, _origin(client), now)
    await deps.client_activity.purge_before(now - RETENTION)
