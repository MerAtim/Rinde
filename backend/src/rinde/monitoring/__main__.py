"""Revisa el registro de seguridad desde la última revisión buena (ADR-0040).

Uso: `python -m rinde.monitoring <informe.md>`. Lo corre el workflow
`alertas-de-seguridad.yml` cada hora; no es parte de la API.

GitHub demora o saltea corridas programadas, a veces por horas. Por eso cada
corrida no mira solo la hora anterior: revisa, hora por hora, todas las horas
completas desde la última corrida que leyó bien. El workflow la pasa en
RINDE_ALERTS_SINCE (fecha ISO 8601). Si no hay, se revisa la hora anterior.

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
    Assessment,
    LogSource,
    LogSourceUnavailableError,
    assess,
    render_report,
)
from rinde.monitoring.infrastructure.render_logs import RenderLogSource

NO_ALERT = 0
ALERT = 1
UNAVAILABLE = 2
HOUR = timedelta(hours=1)
MAX_HOURS = 48
"""Lo más que se recupera de una vez. Render guarda 7 días, pero dos días sin
una sola corrida ya es un problema que se tiene que ver, no ponerse al día."""
MAX_DETAILED_HOURS = 10
"""Horas con alerta que se detallan en el issue. GitHub corta el cuerpo de un
issue a los 65536 caracteres; el resto se nombra en una línea."""


def pending_hours(since: datetime | None, now: datetime) -> tuple[list[datetime], int]:
    """El comienzo de cada hora completa sin revisar y cuántas quedaron afuera.

    Se toma la hora en que empezó la última revisión buena. Si esa corrida
    empezó justo antes del cambio de hora, se repite una hora: se prefiere
    revisar dos veces a saltear una.
    """
    end = _floor_hour(now)
    start = end - HOUR if since is None else _floor_hour(since)
    hours = max(0, (end - start) // HOUR)
    kept = min(hours, MAX_HOURS)
    return [end - HOUR * (kept - i) for i in range(kept)], hours - kept


def _floor_hour(moment: datetime) -> datetime:
    return moment.astimezone(UTC).replace(minute=0, second=0, microsecond=0)


async def run(source: LogSource, now: datetime, since: datetime | None) -> tuple[int, str | None]:
    """El código de salida y, si hay alerta, el informe."""
    hours, skipped = pending_hours(since, now)
    if skipped:
        sys.stdout.write(
            f"::warning::Pasaron más de {MAX_HOURS} horas desde la última revisión buena. "
            f"{skipped} horas quedaron sin revisar.\n"
        )
    if not hours:
        sys.stdout.write("La última hora completa ya estaba revisada.\n")
        return NO_ALERT, None
    assessments: list[Assessment] = []
    try:
        for start in hours:
            assessments.append(
                assess(start, start + HOUR, await source.security_lines(start, start + HOUR))
            )
    except LogSourceUnavailableError as error:
        # Los motivos son textos fijos de render_logs.py: nunca llevan la clave.
        reason = f": {error}" if str(error) else ""
        sys.stderr.write(f"No se pudo leer el registro de Render{reason}.\n")
        return UNAVAILABLE, None

    lines = sum(a.lines_read for a in assessments)
    events = sum(a.events for a in assessments)
    sys.stdout.write(
        f"Revisadas {len(hours)} hora(s), de {hours[0]:%Y-%m-%d %H:%M} a "
        f"{hours[-1] + HOUR:%H:%M} UTC: leídas {lines} líneas, {events} eventos de seguridad.\n"
    )
    alerts = [a for a in assessments if a.alert]
    if not alerts:
        sys.stdout.write("Sin alertas.\n")
        return NO_ALERT, None
    sys.stdout.write(f"Alerta en {len(alerts)} hora(s).\n")
    return ALERT, _report(alerts, len(hours))


def _report(alerts: list[Assessment], reviewed: int) -> str:
    sections = [render_report(a) for a in alerts[:MAX_DETAILED_HOURS]]
    header = f"Horas revisadas en esta corrida: {reviewed}. Con alerta: {len(alerts)}.\n"
    rest = alerts[MAX_DETAILED_HOURS:]
    if rest:
        names = ", ".join(f"{a.start:%Y-%m-%d %H:%M}" for a in rest)
        sections.append(f"También pasaron un umbral, sin detalle por espacio: {names} UTC.\n")
    return "\n---\n\n".join([header, *sections])


def _since() -> datetime | None:
    value = os.environ.get("RINDE_ALERTS_SINCE", "")
    if not value:
        return None
    try:
        since = datetime.fromisoformat(value)
    except ValueError:
        sys.stdout.write(
            "::warning::RINDE_ALERTS_SINCE no es una fecha; se revisa la hora anterior.\n"
        )
        return None
    if since.tzinfo is None:
        sys.stdout.write(
            "::warning::RINDE_ALERTS_SINCE no tiene zona horaria; se revisa la hora anterior.\n"
        )
        return None
    return since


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
        return await run(source, datetime.now(UTC), _since())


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
