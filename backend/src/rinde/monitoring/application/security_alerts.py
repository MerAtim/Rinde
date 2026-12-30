"""Alertas sobre el registro de seguridad (ADR-0040 cierra el hueco de ADR-0035).

Cada hora se leen los eventos de la hora anterior y se cuentan. Si alguno pasa
su umbral, se arma un informe que el workflow publica en un issue. El
repositorio es público: el informe lleva solo conteos, nunca una dirección IP
ni un identificador de cuenta. El detalle queda en el registro de Render.

Las líneas llegan de afuera (la API de Render) y se tratan como cualquier dato
que no es de fiar: lo que no tiene la forma de un evento de Rinde se ignora.
Este módulo no importa el código que escribe el registro; lee su formato, que
es el del OWASP Logging Vocabulary. Un test verifica que cada nombre vigilado
exista en el catálogo de eventos.
"""

import json
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

APP_ID = "rinde.api"
"""El `appid` de las líneas que escribe la API (shared/infrastructure/security_log.py)."""


@dataclass(frozen=True, slots=True)
class SecurityLine:
    """Lo que se usa de una línea: el nombre del evento, sin parámetros, y su origen."""

    event: str
    detail: tuple[str, ...]
    source_ip: str | None


@dataclass(frozen=True, slots=True)
class LogBatch:
    """Las líneas de una ventana. `truncated` si había más de las que se leyeron."""

    messages: Sequence[str]
    truncated: bool


class LogSource(Protocol):
    async def security_lines(self, start: datetime, end: datetime) -> LogBatch:
        """Las líneas del registro de seguridad entre `start` y `end`.

        Lanza `LogSourceUnavailableError` si no se pudieron leer: callarse
        sería decir que no pasó nada.
        """
        ...


class LogSourceUnavailableError(Exception):
    """No se pudo leer el registro."""


def parse_line(message: str) -> SecurityLine | None:
    """El evento de una línea, o `None` si no es una línea de seguridad de Rinde."""
    try:
        data: object = json.loads(message)
    except ValueError:
        return None
    if not isinstance(data, dict) or data.get("appid") != APP_ID:
        return None
    event = data.get("event")
    if not isinstance(event, str) or not event:
        return None
    name, _, params = event.partition(":")
    source_ip = data.get("source_ip")
    return SecurityLine(
        event=name,
        detail=tuple(params.split(",")) if params else (),
        source_ip=source_ip if isinstance(source_ip, str) else None,
    )


@dataclass(frozen=True, slots=True)
class Rule:
    """Un evento y cuántos por hora ya no son ruido."""

    event: str
    threshold: int
    meaning: str
    exclude_detail: str | None = None
    """Un parámetro que saca la línea de la cuenta (las cuentas demo, por ejemplo)."""

    def matches(self, line: SecurityLine) -> bool:
        return line.event == self.event and (
            self.exclude_detail is None or self.exclude_detail not in line.detail
        )


# Umbrales por hora, pensados para el volumen de hoy (unas pocas personas). Una
# persona que se olvida la contraseña genera un puñado de fallas y, como mucho,
# un bloqueo: todo umbral queda por encima de eso. Si el uso crece, se suben.
RULES: tuple[Rule, ...] = (
    Rule("authn_login_fail", 30, "Inicios de sesión fallidos: fuerza bruta o rociado"),
    Rule("authn_login_lock", 5, "Pedidos contra cuentas bloqueadas por intentos fallidos"),
    Rule("authn_mfa_fail", 10, "Códigos de verificación en dos pasos incorrectos"),
    # Uno solo ya avisa: para llegar hicieron falta la contraseña y 20 códigos
    # equivocados en un día (ADR-0050).
    Rule("authn_mfa_lock", 1, "Cuentas en el tope diario de códigos: alguien tiene la contraseña"),
    Rule("authn_reauth_fail", 10, "Contraseñas incorrectas al confirmar una operación sensible"),
    Rule("authn_password_change_fail", 3, "Códigos de recuperación incorrectos"),
    Rule("excess_rate_limit_exceeded", 20, "Pedidos frenados por el tope por dirección"),
    Rule("csrf_rejected", 10, "Pedidos sin el encabezado CSRF"),
    # Los escáneres de internet golpean cualquier dirección pública: el umbral
    # es alto para que solo avise un ataque dirigido al origen de Render.
    Rule("origin_rejected", 100, "Pedidos directos a Render, sin pasar por el Worker"),
    Rule("user_created", 20, "Cuentas nuevas (sin contar las demo)", exclude_detail="demo"),
)

DISTINCT_SOURCES_THRESHOLD = 10
"""Fallas de ingreso desde tantas direcciones distintas: un ataque distribuido."""


@dataclass(frozen=True, slots=True)
class Finding:
    meaning: str
    event: str
    count: int
    threshold: int


@dataclass(frozen=True, slots=True)
class Assessment:
    start: datetime
    end: datetime
    counts: Counter[str]
    findings: tuple[Finding, ...]
    truncated: bool
    lines_read: int
    """Las líneas que trajo Render: dicen que se leyó algo, no solo que no hubo alertas."""
    events: int
    """Las que eran eventos de seguridad de Rinde."""

    @property
    def alert(self) -> bool:
        return bool(self.findings)


def assess(start: datetime, end: datetime, batch: LogBatch) -> Assessment:
    """Cuenta los eventos de la ventana y marca los que pasan su umbral."""
    lines = [line for line in map(parse_line, batch.messages) if line is not None]
    counts: Counter[str] = Counter()
    for rule in RULES:
        counts[rule.event] = sum(1 for line in lines if rule.matches(line))
    findings = [
        Finding(rule.meaning, rule.event, counts[rule.event], rule.threshold)
        for rule in RULES
        if counts[rule.event] >= rule.threshold
    ]

    sources = {line.source_ip for line in lines if line.event == "authn_login_fail"}
    sources.discard(None)
    if len(sources) >= DISTINCT_SOURCES_THRESHOLD:
        findings.append(
            Finding(
                "Direcciones distintas con inicios de sesión fallidos: ataque distribuido",
                "authn_login_fail",
                len(sources),
                DISTINCT_SOURCES_THRESHOLD,
            )
        )
    if batch.truncated:
        # Más líneas de las que se pueden leer en una corrida ya es una anomalía.
        findings.append(
            Finding(
                "Más eventos de los que se pueden leer en una corrida (conteos parciales)",
                "*",
                len(batch.messages),
                len(batch.messages),
            )
        )
    return Assessment(
        start,
        end,
        counts,
        tuple(findings),
        batch.truncated,
        lines_read=len(batch.messages),
        events=len(lines),
    )


def render_report(assessment: Assessment) -> str:
    """El cuerpo del issue, en Markdown. Solo conteos: el repositorio es público."""
    window = (
        f"{assessment.start:%Y-%m-%d %H:%M} a {assessment.end:%H:%M} UTC"
        if assessment.start.date() == assessment.end.date()
        else f"{assessment.start:%Y-%m-%d %H:%M} a {assessment.end:%Y-%m-%d %H:%M} UTC"
    )
    lines = [
        f"Ventana: {window}.",
        f"Líneas leídas: {assessment.lines_read} ({assessment.events} eventos de seguridad).",
        "",
        "Pasaron su umbral:",
        "",
    ]
    lines += [
        f"* {finding.meaning}: {finding.count} (umbral {finding.threshold}, `{finding.event}`)"
        for finding in assessment.findings
    ]
    lines += ["", "Todos los eventos vigilados en la ventana:", ""]
    lines += _table((rule.event, assessment.counts[rule.event]) for rule in RULES)
    lines += [
        "",
        "Qué hacer: buscar el evento en el registro de Render (Logs, filtro por "
        "`rinde.api`) para ver las direcciones y las cuentas. Este issue no las "
        "muestra porque el repositorio es público. Guía: docs/alertas-de-seguridad.md.",
    ]
    return "\n".join(lines) + "\n"


def _table(rows: Iterable[tuple[str, int]]) -> list[str]:
    return ["| Evento | Cantidad |", "|---|---|"] + [f"| `{e}` | {n} |" for e, n in rows]
