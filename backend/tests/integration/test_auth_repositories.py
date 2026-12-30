"""Repositorios de autenticación contra PostgreSQL real. Cada test se deshace al terminar."""

import asyncio
from collections.abc import AsyncIterator
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import delete, func, insert, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from rinde.accounts.infrastructure.tables import accounts
from rinde.auth.application.ports import ClientAction, Session
from rinde.auth.domain.errors import UsernameTakenError
from rinde.auth.domain.user import User
from rinde.auth.domain.username import Username
from rinde.auth.infrastructure.repositories import (
    SqlAlchemyClientActivityRepository,
    SqlAlchemyFailedAttemptRepository,
    SqlAlchemySessionRepository,
    SqlAlchemyTwoFactorFailureRepository,
    SqlAlchemyUserRepository,
)
from rinde.auth.infrastructure.tables import two_factor_failures
from rinde.auth.infrastructure.tables import users as users_table

pytestmark = [pytest.mark.anyio, pytest.mark.integration]

NOW = datetime(2026, 9, 11, 12, tzinfo=UTC)


@pytest.fixture
async def session(database_url: str) -> AsyncIterator[AsyncSession]:
    engine = create_async_engine(database_url)
    async with engine.connect() as connection:
        transaction = await connection.begin()
        db_session = AsyncSession(bind=connection, join_transaction_mode="create_savepoint")
        try:
            yield db_session
        finally:
            await db_session.close()
            await transaction.rollback()
    await engine.dispose()


def _user(name: str = "mechi") -> User:
    return User(
        id=uuid4(),
        username=Username.parse(name),
        password_hash="hash-de-contraseña",
        recovery_code_hash="hash-de-código",
        created_at=NOW,
    )


async def test_users_are_found_by_username_and_by_id(session: AsyncSession) -> None:
    users = SqlAlchemyUserRepository(session)
    user = _user()

    await users.add(user)

    assert await users.by_username(user.username) == user
    assert await users.by_id(user.id) == user
    assert await users.by_username(Username.parse("nadie")) is None


async def test_the_database_rejects_duplicate_usernames(session: AsyncSession) -> None:
    users = SqlAlchemyUserRepository(session)
    await users.add(_user())

    with pytest.raises(UsernameTakenError):
        await users.add(_user())


async def test_credentials_can_be_replaced(session: AsyncSession) -> None:
    users = SqlAlchemyUserRepository(session)
    user = _user()
    await users.add(user)

    await users.update_credentials(user.id, password_hash="nuevo", recovery_code_hash="otro")

    stored = await users.by_id(user.id)
    assert stored is not None
    assert (stored.password_hash, stored.recovery_code_hash) == ("nuevo", "otro")


async def test_sessions_can_be_found_and_revoked(session: AsyncSession) -> None:
    users = SqlAlchemyUserRepository(session)
    sessions = SqlAlchemySessionRepository(session)
    user = _user()
    await users.add(user)
    first, second = (
        Session(
            token_hash=f"{n:064d}",
            user_id=user.id,
            created_at=NOW,
            expires_at=NOW + timedelta(days=30),
        )
        for n in (1, 2)
    )
    await sessions.add(first)
    await sessions.add(second)

    assert await sessions.by_token_hash(first.token_hash) == first
    await sessions.delete(first.token_hash)
    assert await sessions.by_token_hash(first.token_hash) is None
    await sessions.delete_all_for_user(user.id)
    assert await sessions.by_token_hash(second.token_hash) is None


async def test_failed_attempts_are_counted_inside_the_window(session: AsyncSession) -> None:
    attempts = SqlAlchemyFailedAttemptRepository(session)
    username = Username.parse("mechi")
    await attempts.record(username, NOW - timedelta(minutes=30))
    await attempts.record(username, NOW - timedelta(minutes=5))
    await attempts.record(Username.parse("otra"), NOW)

    assert await attempts.count_since(username, NOW - timedelta(minutes=15)) == 1
    await attempts.clear(username)
    assert await attempts.count_since(username, NOW - timedelta(days=1)) == 0


async def test_old_failed_attempts_are_purged(session: AsyncSession) -> None:
    attempts = SqlAlchemyFailedAttemptRepository(session)
    username = Username.parse("mechi")
    await attempts.record(username, NOW - timedelta(hours=2))
    await attempts.record(username, NOW)

    await attempts.purge_before(NOW - timedelta(minutes=15))

    assert await attempts.count_since(username, NOW - timedelta(days=1)) == 1


async def test_client_activity_is_counted_by_action_and_address(
    session: AsyncSession,
) -> None:
    activity = SqlAlchemyClientActivityRepository(session)
    attacker, someone_else = "203.0.113.7", "2001:db8::1"
    await activity.record(ClientAction.LOGIN_FAILURE, attacker, NOW - timedelta(minutes=30))
    await activity.record(ClientAction.LOGIN_FAILURE, attacker, NOW - timedelta(minutes=5))
    await activity.record(ClientAction.REGISTRATION, attacker, NOW)
    await activity.record(ClientAction.LOGIN_FAILURE, someone_else, NOW)

    window = NOW - timedelta(minutes=15)
    assert await activity.count_since(ClientAction.LOGIN_FAILURE, attacker, window) == 1
    assert await activity.count_since(ClientAction.REGISTRATION, attacker, window) == 1
    assert await activity.count_since(ClientAction.LOGIN_FAILURE, someone_else, window) == 1

    await activity.purge_before(NOW - timedelta(minutes=15))

    old = NOW - timedelta(days=1)
    assert await activity.count_since(ClientAction.LOGIN_FAILURE, attacker, old) == 1
    assert await activity.count_since(ClientAction.REGISTRATION, attacker, old) == 1


def _demo(name: str, expires_at: datetime) -> User:
    return replace(_user(name), demo_expires_at=expires_at)


async def test_expired_demos_leave_with_everything_they_own(session: AsyncSession) -> None:
    """ADR-0028: la cascada se lleva sus datos; las vigentes y las comunes quedan."""
    users = SqlAlchemyUserRepository(session)
    expired = _demo("demo-vencida0", NOW + timedelta(hours=2))
    alive = _demo("demo-vigente0", NOW + timedelta(hours=3))
    common = _user()
    for user in (expired, alive, common):
        await users.add(user)
    await session.execute(
        insert(accounts).values(
            id=uuid4(),
            owner_id=expired.id,
            name="Banco",
            kind="bank",
            currency="ARS",
            created_at=NOW,
        )
    )
    before = await users.count_demos()

    await users.lock_demos()
    await users.purge_expired_demos(NOW + timedelta(hours=2))

    assert await users.by_id(expired.id) is None
    assert await users.by_id(alive.id) == alive
    assert await users.by_id(common.id) == common
    assert await users.count_demos() == before - 1
    left = await session.execute(select(accounts).where(accounts.c.owner_id == expired.id))
    assert left.all() == []


@pytest.mark.parametrize(
    ("name", "expires_at", "constraint"),
    [
        # Una cuenta común no puede llamarse demo-algo, ni una demo llamarse de otra forma.
        ("demo-trucha", None, "demo_name_matches"),
        ("mechi", NOW + timedelta(hours=2), "demo_name_matches"),
        ("demo-al-reves", NOW - timedelta(hours=1), "demo_expires_after_created"),
    ],
)
async def test_the_database_keeps_demo_names_and_expiry_together(
    session: AsyncSession, name: str, expires_at: datetime | None, constraint: str
) -> None:
    with pytest.raises(IntegrityError, match=constraint):
        await session.execute(
            insert(users_table).values(
                id=uuid4(),
                username=name,
                password_hash="x",
                recovery_code_hash="x",
                created_at=NOW,
                demo_expires_at=expires_at,
            )
        )


async def test_two_factor_state_is_saved_and_read_back(session: AsyncSession) -> None:
    """ADR-0038: el secreto cifrado entra y sale tal cual, como bytes."""
    users = SqlAlchemyUserRepository(session)
    user = _user()
    await users.add(user)

    await users.update_two_factor(
        user.id, secret=None, pending_secret=b"\x01pendiente", last_step=None
    )
    pending = await users.by_id(user.id)
    assert pending is not None
    assert (pending.totp_secret, pending.totp_pending_secret) == (None, b"\x01pendiente")

    await users.update_two_factor(user.id, secret=b"\x01activo", pending_secret=None, last_step=100)
    active = await users.by_id(user.id)
    assert active is not None
    assert active.two_factor_enabled
    assert (active.totp_secret, active.totp_last_step) == (b"\x01activo", 100)


async def test_a_step_is_claimed_only_if_it_is_newer(session: AsyncSession) -> None:
    users = SqlAlchemyUserRepository(session)
    user = _user()
    await users.add(user)
    await users.update_two_factor(user.id, secret=b"\x01activo", pending_secret=None, last_step=100)

    assert not await users.claim_totp_step(user.id, 100)
    assert not await users.claim_totp_step(user.id, 99)
    assert await users.claim_totp_step(user.id, 101)
    assert not await users.claim_totp_step(user.id, 101)
    stored = await users.by_id(user.id)
    assert stored is not None
    assert stored.totp_last_step == 101


async def test_no_step_is_claimed_without_an_active_second_factor(session: AsyncSession) -> None:
    users = SqlAlchemyUserRepository(session)
    user = _user()
    await users.add(user)

    assert not await users.claim_totp_step(user.id, 1)


async def test_two_factor_failures_are_counted_purged_and_cleared(session: AsyncSession) -> None:
    """ADR-0050: por cuenta y dentro de la ventana."""
    users = SqlAlchemyUserRepository(session)
    failures = SqlAlchemyTwoFactorFailureRepository(session)
    user, stranger = _user(), _user("otra.persona")
    await users.add(user)
    await users.add(stranger)
    for owner, at in (
        (user, NOW - timedelta(hours=25)),
        (user, NOW - timedelta(hours=1)),
        (user, NOW),
        (stranger, NOW),
    ):
        await failures.record(owner.id, at)

    assert await failures.count_since(user.id, NOW - timedelta(hours=24)) == 2
    assert await failures.count_since(user.id, NOW - timedelta(days=2)) == 3

    await failures.purge_before(NOW - timedelta(hours=24))
    assert await failures.count_since(user.id, NOW - timedelta(days=2)) == 2

    await failures.clear(user.id)
    assert await failures.count_since(user.id, NOW - timedelta(days=2)) == 0
    assert await failures.count_since(stranger.id, NOW - timedelta(days=2)) == 1


async def test_simultaneous_codes_cannot_slip_past_the_cap(database_url: str) -> None:
    """ADR-0050: con el candado, de diez pedidos a la vez entran solo los que faltan."""
    engine = create_async_engine(database_url, pool_size=10)
    user = _user(f"carrera-{uuid4().hex[:8]}")
    cap = 3

    async def attempt() -> bool:
        async with AsyncSession(engine) as db_session:
            failures = SqlAlchemyTwoFactorFailureRepository(db_session)
            await SqlAlchemyUserRepository(db_session).lock_two_factor(user.id)
            if await failures.count_since(user.id, NOW) >= cap:
                return False
            # Le da tiempo a los demás de llegar a la misma cuenta.
            await asyncio.sleep(0.02)
            await failures.record(user.id, NOW)
            await db_session.commit()
            return True

    try:
        async with AsyncSession(engine) as db_session:
            await SqlAlchemyUserRepository(db_session).add(user)
            await db_session.commit()

        allowed = await asyncio.gather(*(attempt() for _ in range(10)))

        assert sum(allowed) == cap
        async with engine.connect() as connection:
            stored = await connection.execute(
                select(func.count())
                .select_from(two_factor_failures)
                .where(two_factor_failures.c.user_id == user.id)
            )
            assert stored.scalar_one() == cap
    finally:
        async with engine.begin() as connection:
            await connection.execute(delete(users_table).where(users_table.c.id == user.id))
        await engine.dispose()


async def test_other_sessions_close_and_the_current_one_stays(session: AsyncSession) -> None:
    users = SqlAlchemyUserRepository(session)
    sessions = SqlAlchemySessionRepository(session)
    user, stranger = _user(), _user("otra.persona")
    await users.add(user)
    await users.add(stranger)
    current, other, foreign = (
        Session(
            token_hash=f"{n:064d}",
            user_id=owner.id,
            created_at=NOW,
            expires_at=NOW + timedelta(days=30),
        )
        for n, owner in ((1, user), (2, user), (3, stranger))
    )
    for opened in (current, other, foreign):
        await sessions.add(opened)

    await sessions.delete_others_for_user(user.id, keep_token_hash=current.token_hash)

    assert await sessions.by_token_hash(current.token_hash) == current
    assert await sessions.by_token_hash(other.token_hash) is None
    assert await sessions.by_token_hash(foreign.token_hash) == foreign


@pytest.mark.parametrize(
    ("values", "constraint"),
    [
        ({"totp_secret": b"\x01activo"}, "totp_step_matches_secret"),
        ({"totp_last_step": 5}, "totp_step_matches_secret"),
        ({"totp_secret": b"\x01activo", "totp_last_step": -1}, "totp_step_not_negative"),
    ],
)
async def test_the_database_keeps_the_second_factor_consistent(
    session: AsyncSession, values: dict[str, object], constraint: str
) -> None:
    with pytest.raises(IntegrityError, match=constraint):
        await session.execute(
            insert(users_table).values(
                id=uuid4(),
                username="mechi",
                password_hash="x",
                recovery_code_hash="x",
                created_at=NOW,
                **values,
            )
        )


async def test_the_database_rejects_a_second_factor_on_a_demo(session: AsyncSession) -> None:
    with pytest.raises(IntegrityError, match="demo_without_totp"):
        await session.execute(
            insert(users_table).values(
                id=uuid4(),
                username="demo-con-totp",
                password_hash="x",
                recovery_code_hash="x",
                created_at=NOW,
                demo_expires_at=NOW + timedelta(hours=2),
                totp_pending_secret=b"\x01pendiente",
            )
        )
