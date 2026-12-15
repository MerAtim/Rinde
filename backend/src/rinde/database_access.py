"""Rol de la base con el que corre la API, y sus permisos (ADR-0037).

Uso:
    python -m rinde.database_access                 en producción
    python -m rinde.database_access --set-password  en local y en la CI

Corre después de `alembic upgrade head` y con la misma conexión, la del rol
dueño del esquema (RINDE_MIGRATIONS_DATABASE_URL). Es idempotente: se aplica
en cada despliegue y deja los permisos siempre iguales, también sobre las
tablas que agregue una migración y después de restaurar un respaldo, que se
copia sin permisos (ADR-0033).

El rol de la API lee y escribe filas, y nada más: no crea, cambia ni borra
tablas, no toca los disparadores y no puede cambiar ni borrar la auditoría.

La contraseña y el ingreso:
* En local y en la CI los pone este módulo con `--set-password`, tomando la
  contraseña de RINDE_DATABASE_URL. Viaja ya convertida en verificador SCRAM,
  como hace `\\password` de psql: la contraseña en claro no llega al servidor
  ni a su log.
* En producción, Neon no acepta verificadores y guarda en su historial las
  contraseñas que llegan por SQL. Se sigue su procedimiento: el rol nace sin
  ingreso (NOLOGIN) y con una contraseña descartable, que nadie conoce; la
  verdadera la genera Neon con "Reset password", y el ingreso se habilita a mano
  una sola vez (docs/adr/0037). Sin `--set-password`, este módulo no toca ni
  la contraseña ni el ingreso.
"""

import argparse
import os
import secrets
import sys
from collections.abc import Sequence
from urllib.parse import unquote, urlsplit

import psycopg
from psycopg import sql

from rinde.config import MigrationSettings

API_ROLE = "rinde_api"
# Las auditorías son append-only (ADR-0011): la API agrega filas y nada más.
# El borrado en cascada al cerrar una cuenta (ADR-0034) igual pasa, porque
# PostgreSQL lo ejecuta con los permisos del dueño de la tabla.
APPEND_ONLY_TABLES = ("transaction_audit", "transfer_audit")
# La API no lo necesita; el respaldo, que se conecta con este rol, sí lo lee.
MIGRATIONS_TABLE = "alembic_version"
_DRIVER = "postgresql+psycopg://"
# Atributos que el rol de la API no puede tener: cualquiera de ellos le daría
# más alcance que leer y escribir filas.
_FORBIDDEN_ATTRIBUTES = (
    "rolsuper",
    "rolcreaterole",
    "rolcreatedb",
    "rolreplication",
    "rolbypassrls",
)


class DatabaseAccessError(Exception):
    """La configuración pedida dejaría a la API con más permisos de los que necesita."""


def api_password(database_url: str) -> str:
    """La contraseña del rol de la API, tomada de la URL con que se conecta."""
    parts = urlsplit(database_url)
    if parts.username != API_ROLE:
        msg = f"RINDE_DATABASE_URL tiene que conectarse con el rol {API_ROLE}"
        raise DatabaseAccessError(msg)
    if not parts.password:
        msg = "RINDE_DATABASE_URL no tiene contraseña"
        raise DatabaseAccessError(msg)
    return unquote(parts.password)


def apply(migrations_url: str, password: str | None = None) -> None:
    """Crea el rol si falta y le deja exactamente los permisos de la API."""
    if urlsplit(migrations_url).username == API_ROLE:
        msg = f"Las migraciones no pueden correr con el rol {API_ROLE}, el de la API"
        raise DatabaseAccessError(msg)
    role = sql.Identifier(API_ROLE)
    conninfo = migrations_url.replace(_DRIVER, "postgresql://", 1)
    # Una sola transacción: si algo falla, los permisos quedan como estaban.
    with psycopg.connect(conninfo) as connection, connection.cursor() as cursor:
        cursor.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (API_ROLE,))
        if cursor.fetchone() is None:
            # Neon no deja resetear la contraseña de un rol que no tiene una.
            cursor.execute(
                sql.SQL("CREATE ROLE {} NOLOGIN PASSWORD {}").format(
                    role, sql.Literal(secrets.token_urlsafe(32))
                )
            )
        if password is not None:
            verifier = connection.pgconn.encrypt_password(
                password.encode(), API_ROLE.encode(), b"scram-sha-256"
            )
            cursor.execute(
                sql.SQL("ALTER ROLE {} WITH LOGIN PASSWORD {}").format(
                    role, sql.Literal(verifier.decode())
                )
            )
        _refuse_extra_powers(cursor)
        _grant_row_access(cursor, role)


def _refuse_extra_powers(cursor: psycopg.Cursor[tuple[object, ...]]) -> None:
    attributes = sql.SQL(", ").join(sql.Identifier(name) for name in _FORBIDDEN_ATTRIBUTES)
    cursor.execute(
        sql.SQL("SELECT {} FROM pg_roles WHERE rolname = %s").format(attributes), (API_ROLE,)
    )
    row = cursor.fetchone()
    if row is None or any(row):
        msg = f"El rol {API_ROLE} tiene atributos de administración: quitáselos a mano"
        raise DatabaseAccessError(msg)
    cursor.execute(
        "SELECT r.rolname FROM pg_auth_members m"
        " JOIN pg_roles r ON r.oid = m.roleid"
        " JOIN pg_roles u ON u.oid = m.member"
        " WHERE u.rolname = %s",
        (API_ROLE,),
    )
    inherited = [name for (name,) in cursor.fetchall()]
    if inherited:
        msg = f"El rol {API_ROLE} hereda permisos de {', '.join(map(str, inherited))}"
        raise DatabaseAccessError(msg)


def _grant_row_access(cursor: psycopg.Cursor[tuple[object, ...]], role: sql.Identifier) -> None:
    append_only = sql.SQL(", ").join(sql.Identifier(table) for table in APPEND_ONLY_TABLES)
    statements = (
        # Primero se quita todo: lo que se haya dado a mano no sobrevive.
        "REVOKE ALL ON ALL TABLES IN SCHEMA public FROM {role}",
        "REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM {role}",
        "GRANT USAGE ON SCHEMA public TO {role}",
        "GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO {role}",
        "GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO {role}",
        "REVOKE UPDATE, DELETE ON {append_only} FROM {role}",
        "REVOKE INSERT, UPDATE, DELETE ON {migrations} FROM {role}",
        # Las tablas que cree una migración ya nacen con lectura y escritura,
        # aunque la API arranque antes de que este módulo vuelva a correr.
        "ALTER DEFAULT PRIVILEGES IN SCHEMA public"
        " GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO {role}",
        "ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT USAGE, SELECT ON SEQUENCES TO {role}",
    )
    for statement in statements:
        cursor.execute(
            sql.SQL(statement).format(
                role=role,
                append_only=append_only,
                migrations=sql.Identifier(MIGRATIONS_TABLE),
            )
        )


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        prog="python -m rinde.database_access",
        description=f"Crea el rol {API_ROLE} y le da los permisos de la API (ADR-0037).",
    )
    parser.add_argument(
        "--set-password",
        action="store_true",
        help="pone la contraseña de RINDE_DATABASE_URL; solo en local y en la CI",
    )
    arguments = parser.parse_args(argv)
    try:
        password = None
        if arguments.set_password:
            database_url = os.environ.get("RINDE_DATABASE_URL")
            if not database_url:
                sys.exit("--set-password necesita RINDE_DATABASE_URL")
            password = api_password(database_url)
        apply(MigrationSettings().migrations_database_url.get_secret_value(), password)
    except DatabaseAccessError as error:
        sys.exit(str(error))
    print(f"Permisos del rol {API_ROLE} aplicados.")  # noqa: T201


if __name__ == "__main__":
    main()
