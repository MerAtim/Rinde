"""Revisa la hora anterior del registro de seguridad (ADR-0040).

Uso: `python -m rinde.monitoring <informe.md>`. Lo corre el workflow
`alertas-de-seguridad.yml` cada hora; no es parte de la API.

Sale con 0 si no hay nada que avisar, con 1 si hay alerta (y escribe el
informe en el archivo) y con 2 si no pudo leer el registro: un vigilante que
falla en silencio es peor que no tener ninguno.

Lee la configuración de las variables de entorno RENDER_API_KEY,
RENDER_OWNER_ID y RENDER_SERVICE_ID. La clave nunca se imprime.
"""

import asyncio
import os
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx

from rinde.monitoring.application.security_alerts import (
    LogSource,
    LogSourceUnavailableError,
    assess,
    render_report,
)
from rinde.monitoring.infrastructure.render_logs import RenderLogSource

NO_ALERT = 0
ALERT = 1
UNAVAILABLE = 2
WINDOW = timedelta(hours=1)


def previous_hour(now: datetime) -> tuple[datetime, datetime]:
    """La última hora completa. Con hora fija, una corrida que GitHub demora
    unos minutos sigue revisando la misma ventana, sin huecos ni repetidos."""
    end = now.astimezone(UTC).replace(minute=0, second=0, microsecond=0)
    return end - WINDOW, end


async def run(source: LogSource, now: datetime) -> tuple[int, str | None]:
    """El código de salida y, si hay alerta, el informe."""
    start, end = previous_hour(now)
    try:
        batch = await source.security_lines(start, end)
    except LogSourceUnavailableError as error:
        # Los motivos son textos fijos de render_logs.py: nunca llevan la clave.
        reason = f": {error}" if str(error) else ""
        sys.stderr.write(f"No se pudo leer el registro de Render{reason}.\n")
        return UNAVAILABLE, None
    assessment = assess(start, end, batch)
    sys.stdout.write(
        f"Leídas {assessment.lines_read} líneas entre {start:%H:%M} y {end:%H:%M} UTC, "
        f"{assessment.events} eventos de seguridad.\n"
    )
    if not assessment.alert:
        sys.stdout.write("Sin alertas.\n")
        return NO_ALERT, None
    sys.stdout.write(f"Alerta: {len(assessment.findings)} umbral(es) superado(s).\n")
    return ALERT, render_report(assessment)


async def _check() -> tuple[int, str | None]:
    try:
        api_key = os.environ["RENDER_API_KEY"]
        owner_id = os.environ["RENDER_OWNER_ID"]
        service_id = os.environ["RENDER_SERVICE_ID"]
    except KeyError as missing:
        sys.stderr.write(f"Falta la variable de entorno {missing}.\n")
        return UNAVAILABLE, None
    headers = {"Authorization": f"Bearer {api_key}", "Accept": "application/json"}
    async with httpx.AsyncClient(headers=headers) as client:
        source = RenderLogSource(client, owner_id=owner_id, service_id=service_id)
        return await run(source, datetime.now(UTC))


def main(argv: list[str]) -> int:
    if len(argv) != 2:  # noqa: PLR2004  (el programa y la ruta del informe)
        sys.stderr.write("Uso: python -m rinde.monitoring <informe.md>\n")
        return UNAVAILABLE
    code, report = asyncio.run(_check())
    if report is not None:
        Path(argv[1]).write_text(report, encoding="utf-8", newline="\n")
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv))
