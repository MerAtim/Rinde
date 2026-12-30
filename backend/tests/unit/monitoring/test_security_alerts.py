"""Qué cuenta como alerta y qué dice el informe (ADR-0040)."""

import json
from datetime import UTC, datetime

from rinde.auth.application.ports import SecurityEvent
from rinde.monitoring.application.security_alerts import (
    DISTINCT_SOURCES_THRESHOLD,
    RULES,
    LogBatch,
    assess,
    parse_line,
    render_report,
)

START = datetime(2026, 12, 18, 14, tzinfo=UTC)
END = datetime(2026, 12, 18, 15, tzinfo=UTC)
ACCOUNT = "5f0c3c1e-1111-4222-8333-944444444444"


def line(event: str, source_ip: str | None = "203.0.113.7", appid: str = "rinde.api") -> str:
    fields = {"datetime": "2026-12-18T14:05:00+00:00", "appid": appid, "event": event}
    if source_ip:
        fields["source_ip"] = source_ip
    return json.dumps(fields, separators=(",", ":"))


def batch(*messages: str, truncated: bool = False) -> LogBatch:
    return LogBatch(list(messages), truncated=truncated)


def test_every_watched_event_exists_in_the_api_catalog() -> None:
    # Si se renombra un evento en la API, la regla dejaría de contar en silencio.
    known = {event.value for event in SecurityEvent} | {"csrf_rejected", "origin_rejected"}
    assert {rule.event for rule in RULES} <= known


def test_parse_line_reads_rinde_events_and_ignores_everything_else() -> None:
    parsed = parse_line(line(f"authn_login_lock:{ACCOUNT},maxretries"))
    assert parsed is not None
    assert parsed.event == "authn_login_lock"
    assert parsed.detail == (ACCOUNT, "maxretries")
    assert parsed.source_ip == "203.0.113.7"

    assert parse_line("INFO: Uvicorn running") is None
    assert parse_line(line("authn_login_fail", appid="otra.app")) is None
    assert parse_line('{"appid":"rinde.api","event":42}') is None
    assert parse_line("[1, 2]") is None


def test_below_every_threshold_there_is_no_alert() -> None:
    messages = [line("authn_login_fail") for _ in range(29)] + [line("authn_login_lock")]

    assessment = assess(START, END, batch(*messages))

    assert not assessment.alert
    assert assessment.counts["authn_login_fail"] == 29


def test_a_single_two_factor_lock_raises_an_alert() -> None:
    """ADR-0050: para llegar ahí, alguien tuvo que tener la contraseña."""
    assessment = assess(START, END, batch(line(f"authn_mfa_lock:{ACCOUNT},maxretries")))

    [finding] = assessment.findings
    assert (finding.event, finding.count, finding.threshold) == ("authn_mfa_lock", 1, 1)


def test_reaching_a_threshold_raises_an_alert() -> None:
    assessment = assess(START, END, batch(*[line("authn_login_fail") for _ in range(30)]))

    assert assessment.alert
    [finding] = assessment.findings
    assert (finding.event, finding.count, finding.threshold) == ("authn_login_fail", 30, 30)


def test_demo_accounts_do_not_count_as_new_accounts() -> None:
    demos = [line(f"user_created:{ACCOUNT},demo") for _ in range(50)]

    assessment = assess(START, END, batch(*demos, line(f"user_created:{ACCOUNT}")))

    assert assessment.counts["user_created"] == 1
    assert not assessment.alert


def test_many_sources_failing_to_log_in_is_a_distributed_attack() -> None:
    messages = [
        line("authn_login_fail", f"198.51.100.{i}") for i in range(DISTINCT_SOURCES_THRESHOLD)
    ]

    assessment = assess(START, END, batch(*messages))

    assert [finding.count for finding in assessment.findings] == [DISTINCT_SOURCES_THRESHOLD]


def test_more_lines_than_can_be_read_is_an_alert_by_itself() -> None:
    assessment = assess(START, END, batch(line("authn_login_success"), truncated=True))

    assert assessment.alert
    assert assessment.truncated


def test_the_report_has_counts_but_no_addresses_or_accounts() -> None:
    messages = [line(f"authn_login_fail:{ACCOUNT}", f"198.51.100.{i}") for i in range(40)]

    report = render_report(assess(START, END, batch(*messages)))

    assert "Ventana: 2026-12-18 14:00 a 15:00 UTC." in report
    assert "Inicios de sesión fallidos: fuerza bruta o rociado: 40 (umbral 30" in report
    assert "| `authn_login_fail` | 40 |" in report
    assert "198.51.100" not in report
    assert ACCOUNT not in report
