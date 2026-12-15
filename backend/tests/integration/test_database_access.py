"""El rol de la API lee y escribe filas, y nada más (ADR-0037).

Todos los tests de integración corren con ese rol: si la API necesitara un
permiso que no tiene, fallarían ellos. Estos comprueban lo contrario, que no
tiene ninguno de más.
"""

import psycopg
import pytest
from psycopg import errors

from rinde.database_access import API_ROLE, DatabaseAccessError, api_password, apply, main

pytestmark = pytest.mark.integration


def _connect(url: str) -> psycopg.Connection[tuple[object, ...]]:
    return psycopg.connect(url.replace("postgresql+psycopg://", "postgresql://", 1))


def test_the_tests_run_as_the_api_role(database_url: str) -> None:
    """Sin esto, una base de tests con superusuario haría pasar todo lo demás."""
    with _connect(database_url) as connection:
        row = connection.execute(
            "SELECT current_user, rolsuper, rolcreaterole, rolcreatedb, rolreplication,"
            " rolbypassrls FROM pg_roles WHERE rolname = current_user"
        ).fetchone()

    assert row == (API_ROLE, False, False, False, False, False)


@pytest.mark.parametrize(
    "statement",
    [
        "CREATE TABLE intruder (id integer)",
        "DROP TABLE users",
        "ALTER TABLE users ADD COLUMN intruder integer",
        "TRUNCATE users",
        "ALTER TABLE transaction_audit DISABLE TRIGGER ALL",
        "UPDATE transaction_audit SET action = action",
        "DELETE FROM transaction_audit",
        "UPDATE transfer_audit SET action = action",
        "DELETE FROM transfer_audit",
        "UPDATE alembic_version SET version_num = version_num",
        "DELETE FROM alembic_version",
        f"ALTER ROLE {API_ROLE} WITH CREATEROLE",
    ],
)
def test_the_api_role_cannot_change_the_schema_nor_the_audit(
    database_url: str, statement: str
) -> None:
    with (
        _connect(database_url) as connection,
        pytest.raises(errors.InsufficientPrivilege),
    ):
        connection.execute(statement)


def test_the_api_role_reads_the_migration_for_the_backup(database_url: str) -> None:
    """El respaldo se conecta con este rol y compara la migración (ADR-0033)."""
    with _connect(database_url) as connection:
        version = connection.execute("SELECT version_num FROM alembic_version").fetchone()

    assert version is not None


def test_applying_the_permissions_again_changes_nothing(
    migrations_database_url: str, database_url: str
) -> None:
    """Corre en cada despliegue: dos veces seguidas tiene que dar lo mismo."""
    apply(migrations_database_url, api_password(database_url))
    apply(migrations_database_url, api_password(database_url))

    with _connect(database_url) as connection:
        assert connection.execute("SELECT count(*) FROM users").fetchone() is not None
        with pytest.raises(errors.InsufficientPrivilege):
            connection.execute("DELETE FROM transaction_audit")


def test_without_a_password_the_login_is_left_as_it_is(
    migrations_database_url: str, database_url: str
) -> None:
    """Así corre en producción, donde la contraseña es de Neon."""
    apply(migrations_database_url)

    with _connect(database_url) as connection:
        assert connection.execute("SELECT current_user").fetchone() == (API_ROLE,)


def test_a_missing_role_is_created_with_its_permissions(
    migrations_database_url: str, database_url: str
) -> None:
    """Como en la primera puesta en marcha, o en una base restaurada en otro lado."""
    with _connect(migrations_database_url) as connection:
        connection.execute(f"DROP OWNED BY {API_ROLE}")
        connection.execute(f"DROP ROLE {API_ROLE}")

    apply(migrations_database_url, api_password(database_url))

    with _connect(database_url) as connection:
        assert connection.execute("SELECT count(*) FROM users").fetchone() is not None


def test_main_applies_the_permissions(
    database_url: str, migrations_database_url: str, capsys: pytest.CaptureFixture[str]
) -> None:
    assert database_url
    assert migrations_database_url

    main(["--set-password"])

    assert API_ROLE in capsys.readouterr().out


@pytest.mark.parametrize(
    ("grant", "revoke"),
    [
        (f"ALTER ROLE {API_ROLE} CREATEDB", f"ALTER ROLE {API_ROLE} NOCREATEDB"),
        (
            f"CREATE ROLE rinde_intruder; GRANT rinde_intruder TO {API_ROLE}",
            "DROP ROLE rinde_intruder",
        ),
    ],
    ids=["atributo", "herencia"],
)
def test_refuses_a_role_with_extra_powers(
    migrations_database_url: str, database_url: str, grant: str, revoke: str
) -> None:
    with _connect(migrations_database_url) as connection:
        for statement in grant.split("; "):
            connection.execute(statement)
    try:
        with pytest.raises(DatabaseAccessError, match=API_ROLE):
            apply(migrations_database_url, api_password(database_url))
    finally:
        with _connect(migrations_database_url) as connection:
            connection.execute(revoke)


def test_a_permission_granted_by_hand_does_not_survive(
    migrations_database_url: str, database_url: str
) -> None:
    with _connect(migrations_database_url) as connection:
        connection.execute(f"GRANT TRUNCATE ON users TO {API_ROLE}")

    apply(migrations_database_url, api_password(database_url))

    with _connect(database_url) as connection, pytest.raises(errors.InsufficientPrivilege):
        connection.execute("TRUNCATE users")
