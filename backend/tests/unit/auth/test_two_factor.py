"""Verificación en dos pasos (ADR-0038), con los adaptadores en memoria."""

from datetime import timedelta
from typing import Any
from uuid import uuid4

import pytest

from rinde.auth.application.dependencies import AuthDependencies
from rinde.auth.application.ports import SecurityDetail, SecurityEvent
from rinde.auth.application.sessions import hash_token
from rinde.auth.application.two_factor import MAX_DAILY_CODE_FAILURES, consume_code
from rinde.auth.domain.errors import (
    InvalidCredentialsError,
    NotAuthenticatedError,
    TooManyAttemptsError,
    TwoFactorAlreadyEnabledError,
    TwoFactorCodeInvalidError,
    TwoFactorLockedError,
    TwoFactorNotEnabledError,
    TwoFactorNotForDemoError,
    TwoFactorRequiredError,
    TwoFactorSetupMissingError,
    TwoFactorUnavailableError,
)
from rinde.auth.domain.totp import hotp, time_step
from tests.fakes import RFC_6238_BASE32, TOTP_TEST_SECRET, InMemoryAuthUnitFactory

pytestmark = pytest.mark.anyio

PASSPHRASE = "mi gato come fideos los martes"
NEW_PASSPHRASE = "una frase nueva y bien larga"
WRONG_PASSPHRASE = "otra frase bastante larga"
STEP = timedelta(seconds=30)


def _code(factory: InMemoryAuthUnitFactory, *, steps_ahead: int = 0) -> str:
    """Lo que mostraría la app del celular en este momento."""
    return hotp(TOTP_TEST_SECRET, time_step(factory.clock.now()) + steps_ahead)


def _wrong_code(factory: InMemoryAuthUnitFactory) -> str:
    valid = {_code(factory, steps_ahead=offset) for offset in (-1, 0, 1)}
    return next(code for code in ("000000", "111111", "222222", "333333") if code not in valid)


async def _with_two_factor(factory: InMemoryAuthUnitFactory) -> Any:
    """Una cuenta con la verificación activa. El reloj queda en el paso siguiente."""
    async with factory() as unit:
        registration = await unit.register.execute("mechi", PASSPHRASE)
        await unit.start_two_factor_setup.execute(registration.user.id, PASSPHRASE)
        await unit.enable_two_factor.execute(
            registration.user.id, _code(factory), registration.session_token
        )
    factory.clock.advance(STEP)
    return registration


async def test_setup_returns_the_secret_for_the_app_and_does_not_change_login() -> None:
    factory = InMemoryAuthUnitFactory()

    async with factory() as unit:
        registration = await unit.register.execute("mechi", PASSPHRASE)
        setup = await unit.start_two_factor_setup.execute(registration.user.id, PASSPHRASE)

        assert setup.secret == RFC_6238_BASE32
        assert setup.provisioning_uri.startswith("otpauth://totp/Rinde:mechi?")
        user = factory.users.store[registration.user.id]
        assert user.totp_pending_secret is not None
        assert not user.two_factor_enabled
        # Hasta confirmarla con un código, se sigue entrando solo con la contraseña.
        assert await unit.login.execute("mechi", PASSPHRASE)


async def test_setup_stores_the_secret_sealed_for_its_owner() -> None:
    factory = InMemoryAuthUnitFactory()

    async with factory() as unit:
        registration = await unit.register.execute("mechi", PASSPHRASE)
        await unit.start_two_factor_setup.execute(registration.user.id, PASSPHRASE)

    sealed = factory.users.store[registration.user.id].totp_pending_secret
    assert sealed is not None
    assert factory.cipher.open(sealed, context=registration.user.id.bytes) == TOTP_TEST_SECRET


async def test_setup_asks_for_the_password() -> None:
    factory = InMemoryAuthUnitFactory()

    async with factory() as unit:
        registration = await unit.register.execute("mechi", PASSPHRASE)
        with pytest.raises(InvalidCredentialsError):
            await unit.start_two_factor_setup.execute(registration.user.id, WRONG_PASSPHRASE)

    assert factory.users.store[registration.user.id].totp_pending_secret is None
    assert SecurityEvent.REAUTHENTICATION_FAILED in factory.security_log.names()


async def test_enabling_needs_a_valid_code_from_the_app() -> None:
    factory = InMemoryAuthUnitFactory()

    async with factory() as unit:
        registration = await unit.register.execute("mechi", PASSPHRASE)
        await unit.start_two_factor_setup.execute(registration.user.id, PASSPHRASE)
        with pytest.raises(TwoFactorCodeInvalidError):
            await unit.enable_two_factor.execute(
                registration.user.id, _wrong_code(factory), registration.session_token
            )
        assert not factory.users.store[registration.user.id].two_factor_enabled

        await unit.enable_two_factor.execute(
            registration.user.id, _code(factory), registration.session_token
        )

    user = factory.users.store[registration.user.id]
    assert user.two_factor_enabled
    assert user.totp_pending_secret is None
    assert user.totp_last_step == time_step(factory.clock.now())
    assert factory.security_log.names()[-1] == SecurityEvent.TWO_FACTOR_ENABLED


async def test_enabling_without_starting_the_setup_fails() -> None:
    factory = InMemoryAuthUnitFactory()

    async with factory() as unit:
        registration = await unit.register.execute("mechi", PASSPHRASE)
        with pytest.raises(TwoFactorSetupMissingError):
            await unit.enable_two_factor.execute(
                registration.user.id, _code(factory), registration.session_token
            )


async def test_enabling_closes_every_other_session() -> None:
    factory = InMemoryAuthUnitFactory()

    async with factory() as unit:
        registration = await unit.register.execute("mechi", PASSPHRASE)
        other = await unit.login.execute("mechi", PASSPHRASE)
        await unit.start_two_factor_setup.execute(registration.user.id, PASSPHRASE)
        await unit.enable_two_factor.execute(
            registration.user.id, _code(factory), registration.session_token
        )

    assert hash_token(registration.session_token) in factory.sessions.store
    assert hash_token(other) not in factory.sessions.store


async def test_it_cannot_be_set_up_twice() -> None:
    factory = InMemoryAuthUnitFactory()
    registration = await _with_two_factor(factory)

    async with factory() as unit:
        with pytest.raises(TwoFactorAlreadyEnabledError):
            await unit.start_two_factor_setup.execute(registration.user.id, PASSPHRASE)
        with pytest.raises(TwoFactorAlreadyEnabledError):
            await unit.enable_two_factor.execute(
                registration.user.id, _code(factory), registration.session_token
            )


async def test_a_demo_has_no_second_factor() -> None:
    factory = InMemoryAuthUnitFactory()

    async with factory() as unit:
        demo = await unit.start_demo.execute()
        user = await unit.authenticate.execute(demo.session_token)
        with pytest.raises(TwoFactorNotForDemoError):
            await unit.start_two_factor_setup.execute(user.id, PASSPHRASE)


async def test_login_asks_for_the_code_once_the_password_is_right() -> None:
    factory = InMemoryAuthUnitFactory()
    await _with_two_factor(factory)

    async with factory() as unit:
        with pytest.raises(InvalidCredentialsError):
            await unit.login.execute("mechi", WRONG_PASSPHRASE, two_factor_code=_code(factory))
        with pytest.raises(TwoFactorRequiredError):
            await unit.login.execute("mechi", PASSPHRASE)

        assert await unit.login.execute("mechi", PASSPHRASE, two_factor_code=_code(factory))
    assert factory.security_log.names()[-1] == SecurityEvent.LOGIN_SUCCEEDED


async def test_asking_for_the_code_does_not_count_as_a_failure() -> None:
    factory = InMemoryAuthUnitFactory()
    await _with_two_factor(factory)

    async with factory() as unit:
        for _ in range(15):
            with pytest.raises(TwoFactorRequiredError):
                await unit.login.execute("mechi", PASSPHRASE)

        assert await unit.login.execute("mechi", PASSPHRASE, two_factor_code=_code(factory))


async def test_a_code_cannot_be_used_twice() -> None:
    factory = InMemoryAuthUnitFactory()
    await _with_two_factor(factory)
    code = _code(factory)

    async with factory() as unit:
        await unit.login.execute("mechi", PASSPHRASE, two_factor_code=code)
        with pytest.raises(TwoFactorCodeInvalidError):
            await unit.login.execute("mechi", PASSPHRASE, two_factor_code=code)

        factory.clock.advance(STEP)
        assert await unit.login.execute("mechi", PASSPHRASE, two_factor_code=_code(factory))


async def test_the_code_used_to_enable_it_does_not_open_a_session() -> None:
    factory = InMemoryAuthUnitFactory()

    async with factory() as unit:
        registration = await unit.register.execute("mechi", PASSPHRASE)
        await unit.start_two_factor_setup.execute(registration.user.id, PASSPHRASE)
        code = _code(factory)
        await unit.enable_two_factor.execute(registration.user.id, code, registration.session_token)

        with pytest.raises(TwoFactorCodeInvalidError):
            await unit.login.execute("mechi", PASSPHRASE, two_factor_code=code)


async def test_wrong_codes_lock_the_account_like_wrong_passwords() -> None:
    factory = InMemoryAuthUnitFactory()
    await _with_two_factor(factory)
    wrong = _wrong_code(factory)

    async with factory() as unit:
        for _ in range(10):
            with pytest.raises(TwoFactorCodeInvalidError):
                await unit.login.execute("mechi", PASSPHRASE, two_factor_code=wrong)
        with pytest.raises(TooManyAttemptsError):
            await unit.login.execute("mechi", PASSPHRASE, two_factor_code=_code(factory))

    assert factory.security_log.names().count(SecurityEvent.TWO_FACTOR_FAILED) == 10


async def _fail_codes(factory: InMemoryAuthUnitFactory, times: int) -> None:
    """Falla de a un código cada dos minutos: nunca llega al tope de 15 minutos."""
    async with factory() as unit:
        for _ in range(times):
            factory.clock.advance(timedelta(minutes=2))
            with pytest.raises(TwoFactorCodeInvalidError):
                await unit.login.execute("mechi", PASSPHRASE, two_factor_code=_wrong_code(factory))


async def test_the_daily_cap_stops_even_the_right_code() -> None:
    """ADR-0050: ir despacio esquiva el tope de 15 minutos, pero no el del día."""
    factory = InMemoryAuthUnitFactory()
    registration = await _with_two_factor(factory)
    await _fail_codes(factory, MAX_DAILY_CODE_FAILURES)

    async with factory() as unit:
        with pytest.raises(TwoFactorLockedError) as locked:
            await unit.login.execute("mechi", PASSPHRASE, two_factor_code=_code(factory))
        with pytest.raises(TwoFactorLockedError):
            await unit.disable_two_factor.execute(registration.user.id, PASSPHRASE, _code(factory))

    assert locked.value.retry_after_seconds == 24 * 60 * 60
    last = factory.security_log.events[-1]
    assert last.event == SecurityEvent.TWO_FACTOR_LOCKED
    assert last.params == (registration.user.id, SecurityDetail.MAX_RETRIES)


async def test_one_failure_below_the_daily_cap_still_lets_in() -> None:
    factory = InMemoryAuthUnitFactory()
    await _with_two_factor(factory)
    await _fail_codes(factory, MAX_DAILY_CODE_FAILURES - 1)

    async with factory() as unit:
        assert await unit.login.execute("mechi", PASSPHRASE, two_factor_code=_code(factory))
    assert factory.users.two_factor_locks == MAX_DAILY_CODE_FAILURES


async def test_the_daily_cap_lifts_after_a_day_and_old_failures_are_purged() -> None:
    factory = InMemoryAuthUnitFactory()
    await _with_two_factor(factory)
    await _fail_codes(factory, MAX_DAILY_CODE_FAILURES)
    factory.clock.advance(timedelta(hours=24, seconds=1))

    async with factory() as unit:
        assert await unit.login.execute("mechi", PASSPHRASE, two_factor_code=_code(factory))
    await _fail_codes(factory, 1)
    assert len(factory.two_factor_failures.failures) == 1


async def test_signing_in_does_not_reset_the_daily_count() -> None:
    """Si lo reiniciara, cada ingreso del dueño le daría 20 intentos más al atacante."""
    factory = InMemoryAuthUnitFactory()
    await _with_two_factor(factory)
    await _fail_codes(factory, MAX_DAILY_CODE_FAILURES - 1)

    async with factory() as unit:
        await unit.login.execute("mechi", PASSPHRASE, two_factor_code=_code(factory))
    await _fail_codes(factory, 1)

    async with factory() as unit:
        with pytest.raises(TwoFactorLockedError):
            await unit.login.execute("mechi", PASSPHRASE, two_factor_code=_code(factory))


async def test_the_daily_cap_of_one_account_does_not_touch_another() -> None:
    factory = InMemoryAuthUnitFactory()
    await _with_two_factor(factory)
    await _fail_codes(factory, MAX_DAILY_CODE_FAILURES)

    async with factory() as unit:
        other = await unit.register.execute("otra.cuenta", PASSPHRASE)
        await unit.start_two_factor_setup.execute(other.user.id, PASSPHRASE)
        await unit.enable_two_factor.execute(other.user.id, _code(factory), other.session_token)
        factory.clock.advance(STEP)
        assert await unit.login.execute("otra.cuenta", PASSPHRASE, two_factor_code=_code(factory))


async def test_the_recovery_code_is_the_way_out_of_the_daily_cap() -> None:
    factory = InMemoryAuthUnitFactory()
    registration = await _with_two_factor(factory)
    await _fail_codes(factory, MAX_DAILY_CODE_FAILURES)
    factory.clock.advance(timedelta(minutes=15))

    async with factory() as unit:
        await unit.recover.execute("mechi", registration.recovery_code, NEW_PASSPHRASE)
        assert await unit.login.execute("mechi", NEW_PASSPHRASE)
    assert factory.two_factor_failures.failures == []


async def test_disabling_it_forgets_the_failures_of_that_secret() -> None:
    factory = InMemoryAuthUnitFactory()
    registration = await _with_two_factor(factory)
    await _fail_codes(factory, 3)

    async with factory() as unit:
        await unit.disable_two_factor.execute(registration.user.id, PASSPHRASE, _code(factory))
    assert factory.two_factor_failures.failures == []


async def test_wrong_codes_while_enabling_do_not_count_for_the_daily_cap() -> None:
    factory = InMemoryAuthUnitFactory()

    async with factory() as unit:
        registration = await unit.register.execute("mechi", PASSPHRASE)
        await unit.start_two_factor_setup.execute(registration.user.id, PASSPHRASE)
        with pytest.raises(TwoFactorCodeInvalidError):
            await unit.enable_two_factor.execute(
                registration.user.id, _wrong_code(factory), registration.session_token
            )
    assert factory.two_factor_failures.failures == []


async def test_a_malformed_code_is_rejected_without_counting() -> None:
    factory = InMemoryAuthUnitFactory()
    await _with_two_factor(factory)

    async with factory() as unit:
        for _ in range(15):
            with pytest.raises(TwoFactorCodeInvalidError):
                await unit.login.execute("mechi", PASSPHRASE, two_factor_code="abc")

        assert await unit.login.execute("mechi", PASSPHRASE, two_factor_code=_code(factory))
    assert factory.two_factor_failures.failures == []


async def test_disabling_asks_for_the_password_and_a_code() -> None:
    factory = InMemoryAuthUnitFactory()
    registration = await _with_two_factor(factory)
    user_id = registration.user.id

    async with factory() as unit:
        with pytest.raises(InvalidCredentialsError):
            await unit.disable_two_factor.execute(user_id, WRONG_PASSPHRASE, _code(factory))
        with pytest.raises(TwoFactorCodeInvalidError):
            await unit.disable_two_factor.execute(user_id, PASSPHRASE, _wrong_code(factory))
        assert factory.users.store[user_id].two_factor_enabled

        await unit.disable_two_factor.execute(user_id, PASSPHRASE, _code(factory))

        user = factory.users.store[user_id]
        assert not user.two_factor_enabled
        assert user.totp_last_step is None
        assert factory.security_log.names()[-1] == SecurityEvent.TWO_FACTOR_DISABLED
        assert await unit.login.execute("mechi", PASSPHRASE)


async def test_disabling_when_it_is_not_enabled_fails() -> None:
    factory = InMemoryAuthUnitFactory()

    async with factory() as unit:
        registration = await unit.register.execute("mechi", PASSPHRASE)
        with pytest.raises(TwoFactorNotEnabledError):
            await unit.disable_two_factor.execute(registration.user.id, PASSPHRASE, "123456")


async def test_the_recovery_code_turns_it_off_for_whoever_lost_the_phone() -> None:
    factory = InMemoryAuthUnitFactory()
    registration = await _with_two_factor(factory)

    async with factory() as unit:
        await unit.recover.execute("mechi", registration.recovery_code, NEW_PASSPHRASE)

        assert not factory.users.store[registration.user.id].two_factor_enabled
        assert await unit.login.execute("mechi", NEW_PASSPHRASE)

    disabled = [
        recorded
        for recorded in factory.security_log.events
        if recorded.event == SecurityEvent.TWO_FACTOR_DISABLED
    ]
    assert len(disabled) == 1
    assert SecurityDetail.RECOVERY in disabled[0].params


async def test_recovery_also_discards_a_setup_that_was_never_confirmed() -> None:
    factory = InMemoryAuthUnitFactory()

    async with factory() as unit:
        registration = await unit.register.execute("mechi", PASSPHRASE)
        await unit.start_two_factor_setup.execute(registration.user.id, PASSPHRASE)
        await unit.recover.execute("mechi", registration.recovery_code, NEW_PASSPHRASE)

    assert factory.users.store[registration.user.id].totp_pending_secret is None
    assert SecurityEvent.TWO_FACTOR_DISABLED not in factory.security_log.names()


async def test_without_the_encryption_key_it_fails_closed() -> None:
    factory = InMemoryAuthUnitFactory()
    await _with_two_factor(factory)
    factory.cipher.available = False

    async with factory() as unit:
        with pytest.raises(TwoFactorUnavailableError):
            await unit.login.execute("mechi", PASSPHRASE, two_factor_code=_code(factory))
        registration = await unit.register.execute("otra.cuenta", PASSPHRASE)
        with pytest.raises(TwoFactorUnavailableError):
            await unit.start_two_factor_setup.execute(registration.user.id, PASSPHRASE)


async def test_when_another_request_used_the_code_first_it_counts_as_a_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """La base decide la carrera: si otro pedido marcó el paso antes, este pierde."""
    factory = InMemoryAuthUnitFactory()
    await _with_two_factor(factory)

    async def already_claimed(user_id: object, step: int) -> bool:
        return False

    monkeypatch.setattr(factory.users, "claim_totp_step", already_claimed)

    async with factory() as unit:
        with pytest.raises(TwoFactorCodeInvalidError):
            await unit.login.execute("mechi", PASSPHRASE, two_factor_code=_code(factory))

    assert factory.security_log.names()[-1] == SecurityEvent.TWO_FACTOR_FAILED
    assert len(factory.failed_attempts.attempts) == 1


async def test_an_unknown_account_cannot_set_it_up() -> None:
    factory = InMemoryAuthUnitFactory()

    async with factory() as unit:
        with pytest.raises(NotAuthenticatedError):
            await unit.start_two_factor_setup.execute(uuid4(), PASSPHRASE)


async def test_a_code_is_never_checked_against_an_account_without_a_second_factor() -> None:
    factory = InMemoryAuthUnitFactory()

    async with factory() as unit:
        registration = await unit.register.execute("mechi", PASSPHRASE)
    deps = AuthDependencies(
        users=factory.users,
        sessions=factory.sessions,
        failed_attempts=factory.failed_attempts,
        two_factor_failures=factory.two_factor_failures,
        client_activity=factory.client_activity,
        transaction=factory.transaction,
        services=factory.services,
    )
    with pytest.raises(TwoFactorNotEnabledError):
        await consume_code(deps, registration.user, "123456", None)
