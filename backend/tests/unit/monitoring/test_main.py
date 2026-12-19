"""El punto de entrada del workflow: horas pendientes, informe y códigos de salida (ADR-0040)."""

import json
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

import httpx
import pytest

from rinde.monitoring import __main__ as monitoring_main
from rinde.monitoring.__main__ import (
    ALERT,
    MAX_DETAILED_HOURS,
    MAX_HOURS,
    NO_ALERT,
    UNAVAILABLE,
    main,
    pending_hours,
    run,
)
from rinde.monitoring.application.security_alerts import LogBatch, LogSourceUnavailableError

pytestmark = pytest.mark.anyio

NOW = datetime(2026, 12, 18, 15, 17, 42, tzinfo=UTC)
H = timedelta(hours=1)
QUIET = LogBatch([], truncated=False)


class FakeSource:
    """Devuelve el lote de cada hora; `None` en una hora es una falla de lectura."""

    def __init__(self, batch: LogBatch | None = QUIET, **by_hour: LogBatch | None) -> None:
        self.batch = batch
        self.by_hour = by_hour
        self.windows: list[tuple[datetime, datetime]] = []

    async def security_lines(self, start: datetime, end: datetime) -> LogBatch:
        self.windows.append((start, end))
        batch = self.by_hour.get(f"h{start:%H}", self.batch)
        if batch is None:
            raise LogSourceUnavailableError
        return batch


def failures(count: int) -> LogBatch:
    line = json.dumps({"appid": "rinde.api", "event": "authn_login_fail"})
    return LogBatch([line] * count, truncated=False)


def at(hour: int) -> datetime:
    return datetime(2026, 12, 18, hour, tzinfo=UTC)


def test_without_a_previous_check_it_reviews_the_last_complete_hour() -> None:
    assert pending_hours(None, NOW) == ([at(14)], 0)


def test_it_reviews_every_hour_since_the_last_good_check() -> None:
    """GitHub demoró la corrida: la última buena empezó a las 11:20."""
    since = datetime(2026, 12, 18, 11, 20, tzinfo=UTC)

    assert pending_hours(since, NOW) == ([at(11), at(12), at(13), at(14)], 0)


def test_a_check_that_started_in_another_time_zone_counts_the_same() -> None:
    since = datetime(2026, 12, 18, 5, 59, tzinfo=timezone(-3 * H))  # 08:59 UTC

    assert pending_hours(since, NOW)[0][0] == at(8)


def test_an_hour_already_reviewed_is_not_reviewed_again() -> None:
    assert pending_hours(datetime(2026, 12, 18, 15, 2, tzinfo=UTC), NOW) == ([], 0)
    assert pending_hours(NOW + H, NOW) == ([], 0)


def test_after_a_long_gap_it_keeps_the_latest_hours_and_counts_the_rest() -> None:
    hours, skipped = pending_hours(at(15) - H * (MAX_HOURS + 5), NOW)

    assert len(hours) == MAX_HOURS
    assert hours[-1] == at(14)
    assert skipped == 5


async def test_without_alert_it_exits_zero_and_says_what_it_read(
    capsys: pytest.CaptureFixture[str],
) -> None:
    fake = FakeSource(LogBatch([*failures(3).messages, "no es un evento"], truncated=False))

    assert await run(fake, NOW, at(12)) == (NO_ALERT, None)

    assert fake.windows == [(at(12), at(13)), (at(13), at(14)), (at(14), at(15))]
    out = capsys.readouterr().out
    assert "Revisadas 3 hora(s), de 2026-12-18 12:00 a 15:00 UTC" in out
    assert "leídas 12 líneas, 9 eventos de seguridad." in out
    assert "Sin alertas." in out


async def test_thresholds_apply_per_hour_not_to_the_sum() -> None:
    """20 fallas por hora durante tres horas no son 60 en una hora."""
    assert await run(FakeSource(failures(20)), NOW, at(12)) == (NO_ALERT, None)


async def test_with_alert_it_reports_only_the_hours_that_crossed_a_threshold() -> None:
    code, report = await run(FakeSource(h13=failures(30)), NOW, at(12))

    assert code == ALERT
    assert report is not None
    assert "Horas revisadas en esta corrida: 3. Con alerta: 1." in report
    assert "Ventana: 2026-12-18 13:00 a 14:00 UTC." in report
    assert "12:00 a 13:00" not in report


async def test_many_alerting_hours_are_named_but_not_all_detailed() -> None:
    since = at(15) - H * (MAX_DETAILED_HOURS + 1)

    code, report = await run(FakeSource(failures(30)), NOW, since)

    assert code == ALERT
    assert report is not None
    assert report.count("Ventana:") == MAX_DETAILED_HOURS
    assert "sin detalle por espacio: 2026-12-18 14:00 UTC" in report


async def test_a_long_gap_is_reported_as_a_warning(capsys: pytest.CaptureFixture[str]) -> None:
    await run(FakeSource(), NOW, at(14) - H * (MAX_HOURS + 2))

    assert "::warning::" in capsys.readouterr().out


async def test_nothing_pending_is_not_an_alert(capsys: pytest.CaptureFixture[str]) -> None:
    fake = FakeSource()

    assert await run(fake, NOW, NOW) == (NO_ALERT, None)
    assert fake.windows == []
    assert "ya estaba revisada" in capsys.readouterr().out


async def test_if_any_hour_cannot_be_read_the_whole_run_says_so() -> None:
    """Así la corrida no cuenta como buena y la próxima vuelve a revisar todo."""
    assert await run(FakeSource(h13=None), NOW, at(12)) == (UNAVAILABLE, None)


async def test_it_says_why_the_log_could_not_be_read(
    capsys: pytest.CaptureFixture[str],
) -> None:
    class WrongService(FakeSource):
        async def security_lines(self, start: datetime, end: datetime) -> LogBatch:
            raise LogSourceUnavailableError("el servicio es de otro espacio de trabajo")

    assert await run(WrongService(), NOW, None) == (UNAVAILABLE, None)
    assert "el servicio es de otro espacio de trabajo" in capsys.readouterr().err


def test_without_configuration_it_fails_loudly_and_writes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for name in ("RENDER_API_KEY", "RENDER_OWNER_ID", "RENDER_SERVICE_ID"):
        monkeypatch.delenv(name, raising=False)
    report = tmp_path / "informe.md"

    assert main(["rinde.monitoring", str(report)]) == UNAVAILABLE
    assert main(["rinde.monitoring"]) == UNAVAILABLE
    assert not report.exists()


@pytest.mark.parametrize(
    ("since", "expected_windows"),
    [
        (None, 1),
        ("", 1),
        ("no es una fecha", 1),
        ("2026-12-18T10:00:00", 1),  # sin zona horaria: no se adivina
        ("2026-12-18T10:30:00Z", 5),
    ],
)
def test_with_configuration_it_reads_with_the_key_and_writes_the_report(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    since: str | None,
    expected_windows: int,
) -> None:
    monkeypatch.setenv("RENDER_API_KEY", "clave")
    monkeypatch.setenv("RENDER_OWNER_ID", "tea-owner")
    monkeypatch.setenv("RENDER_SERVICE_ID", "srv-api")
    if since is None:
        monkeypatch.delenv("RINDE_ALERTS_SINCE", raising=False)
    else:
        monkeypatch.setenv("RINDE_ALERTS_SINCE", since)
    monkeypatch.setattr(monitoring_main, "datetime", _FrozenDatetime)
    seen: dict[str, object] = {}
    sources: list[FakeSource] = []

    class Source(FakeSource):
        def __init__(self, client: httpx.AsyncClient, *, owner_id: str, service_id: str) -> None:
            super().__init__(failures(30))
            seen.update(auth=client.headers["Authorization"], owner=owner_id, service=service_id)
            sources.append(self)

    monkeypatch.setattr(monitoring_main, "RenderLogSource", Source)
    report = tmp_path / "informe.md"

    assert main(["rinde.monitoring", str(report)]) == ALERT
    assert seen == {"auth": "Bearer clave", "owner": "tea-owner", "service": "srv-api"}
    assert len(sources[0].windows) == expected_windows
    assert "authn_login_fail" in report.read_text(encoding="utf-8")


class _FrozenDatetime(datetime):
    @classmethod
    def now(cls, tz: object = None) -> _FrozenDatetime:
        return cls.fromtimestamp(NOW.timestamp(), tz=UTC)
