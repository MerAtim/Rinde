"""El punto de entrada del workflow: ventana, informe y códigos de salida (ADR-0040)."""

import json
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest

from rinde.monitoring import __main__ as monitoring_main
from rinde.monitoring.__main__ import ALERT, NO_ALERT, UNAVAILABLE, main, previous_hour, run
from rinde.monitoring.application.security_alerts import LogBatch, LogSourceUnavailableError

pytestmark = pytest.mark.anyio

NOW = datetime(2026, 12, 18, 15, 17, 42, tzinfo=UTC)


class FakeSource:
    def __init__(self, batch: LogBatch | None) -> None:
        self.batch = batch
        self.windows: list[tuple[datetime, datetime]] = []

    async def security_lines(self, start: datetime, end: datetime) -> LogBatch:
        self.windows.append((start, end))
        if self.batch is None:
            raise LogSourceUnavailableError
        return self.batch


def failures(count: int) -> LogBatch:
    line = json.dumps({"appid": "rinde.api", "event": "authn_login_fail"})
    return LogBatch([line] * count, truncated=False)


def test_the_window_is_the_last_complete_hour_even_if_the_run_is_late() -> None:
    assert previous_hour(NOW) == (
        datetime(2026, 12, 18, 14, tzinfo=UTC),
        datetime(2026, 12, 18, 15, tzinfo=UTC),
    )


async def test_without_alert_it_exits_zero_with_no_report() -> None:
    fake = FakeSource(failures(3))

    assert await run(fake, NOW) == (NO_ALERT, None)
    assert fake.windows == [previous_hour(NOW)]


async def test_it_says_how_many_lines_it_read(capsys: pytest.CaptureFixture[str]) -> None:
    batch = LogBatch([*failures(3).messages, "una línea que no es un evento"], truncated=False)

    await run(FakeSource(batch), NOW)

    out = capsys.readouterr().out
    assert "Leídas 4 líneas entre 14:00 y 15:00 UTC, 3 eventos de seguridad." in out
    assert "Sin alertas." in out


async def test_with_alert_it_returns_the_report() -> None:
    code, report = await run(FakeSource(failures(30)), NOW)

    assert code == ALERT
    assert report is not None
    assert "authn_login_fail" in report
    assert "Líneas leídas: 30 (30 eventos de seguridad)." in report


async def test_if_the_log_cannot_be_read_it_says_so() -> None:
    assert await run(FakeSource(None), NOW) == (UNAVAILABLE, None)


async def test_it_says_why_the_log_could_not_be_read(
    capsys: pytest.CaptureFixture[str],
) -> None:
    class WrongService(FakeSource):
        async def security_lines(self, start: datetime, end: datetime) -> LogBatch:
            raise LogSourceUnavailableError("el servicio es de otro espacio de trabajo")

    assert await run(WrongService(None), NOW) == (UNAVAILABLE, None)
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


def test_with_configuration_it_reads_with_the_key_and_writes_the_report(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("RENDER_API_KEY", "clave")
    monkeypatch.setenv("RENDER_OWNER_ID", "tea-owner")
    monkeypatch.setenv("RENDER_SERVICE_ID", "srv-api")
    seen: dict[str, object] = {}

    class Source(FakeSource):
        def __init__(self, client: httpx.AsyncClient, *, owner_id: str, service_id: str) -> None:
            super().__init__(failures(30))
            seen.update(auth=client.headers["Authorization"], owner=owner_id, service=service_id)

    monkeypatch.setattr(monitoring_main, "RenderLogSource", Source)
    report = tmp_path / "informe.md"

    assert main(["rinde.monitoring", str(report)]) == ALERT
    assert seen == {"auth": "Bearer clave", "owner": "tea-owner", "service": "srv-api"}
    assert "authn_login_fail" in report.read_text(encoding="utf-8")
