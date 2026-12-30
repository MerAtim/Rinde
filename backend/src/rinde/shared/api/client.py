"""Dirección de origen del pedido.

La API corre detrás de dos saltos: el Worker de Cloudflare y el balanceador de
Render. La dirección de la conexión es entonces la del último proxy y no sirve
para contar nada. El Worker conoce la del visitante y la manda en
`X-Rinde-Client-IP`, pisando la que el visitante haya escrito.

`CF-Connecting-IP` no alcanza: en los pedidos que hace un Worker, Cloudflare la
cambia por una dirección fija, y todos los visitantes parecerían uno solo
(ADR-0051).

El origen de Render es alcanzable desde internet, y quien lo llamara directo
podría inventar la cabecera. Por eso en producción la API solo atiende pedidos
que traen el secreto que agrega el Worker (ADR-0032): la cabecera solo puede
venir del Worker.

La dirección se valida antes de usarla: es un dato que viene de afuera y termina
en la base, así que se trata como cualquier otra entrada no confiable.

Vive en el kernel compartido porque la usan los límites de auth y el registro
de eventos de seguridad de toda la API (ADR-0035).
"""

from ipaddress import ip_address
from typing import Annotated

from fastapi import Depends, Request

# En orden de confianza. X-Forwarded-For puede traer una cadena de direcciones
# separadas por coma; la primera es la del cliente.
FORWARDED_HEADERS = ("x-rinde-client-ip", "cf-connecting-ip", "x-forwarded-for")


def _parse(value: str) -> str | None:
    candidate = value.split(",", maxsplit=1)[0].strip()
    try:
        return str(ip_address(candidate))
    except ValueError:
        return None


def client_address(request: Request) -> str | None:
    """Devuelve None cuando no se puede determinar; el límite falla abierto."""
    for header in FORWARDED_HEADERS:
        raw = request.headers.get(header)
        if raw and (parsed := _parse(raw)):
            return parsed
    # Sin proxy en el medio, la dirección de la conexión sirve. Se valida igual:
    # solo se guardan direcciones de verdad.
    return _parse(request.client.host) if request.client else None


ClientAddress = Annotated[str | None, Depends(client_address)]
