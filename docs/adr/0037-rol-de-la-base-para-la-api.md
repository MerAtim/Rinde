# ADR-0037: Un rol de la base para las migraciones y otro, que solo lee y escribe filas, para la API

* **Estado:** Aceptado
* **Fecha:** 2026-12-15

## Contexto

Hasta ahora la API y las migraciones usaban la misma conexión, `RINDE_DATABASE_URL`, con el rol dueño del esquema, el que crea Neon con el proyecto (en Rinde, `rinde_owner`). Ese rol puede crear y borrar tablas, desactivar los disparadores que hacen append-only la auditoría ([ADR-0011](0011-modelo-de-movimientos.md)) y, por ser miembro de `neon_superuser`, crear roles y saltear la seguridad por filas. Una inyección SQL o un robo del secreto de Render alcanzarían todo eso. Era el primer riesgo aceptado del [modelo de amenazas](../modelo-de-amenazas.md).

El principio de mínimo privilegio (OWASP Database Security Cheat Sheet y la guía de PostgreSQL sobre privilegios) pide que la aplicación se conecte con un rol que tenga solo lo que usa. La API usa lectura y escritura de filas y un candado consultivo (`pg_advisory_xact_lock`), que no requiere permisos. No crea ni altera objetos.

Hechos de Neon verificados el 2026-12-15 en su documentación de roles:

* Los roles creados desde la consola, la CLI o la API de Neon entran en `neon_superuser`, con `CREATEROLE`, `CREATEDB`, `BYPASSRLS` y `REPLICATION`. Los creados por SQL empiezan sin nada de eso.
* Neon solo acepta contraseñas en claro (rechaza un verificador SCRAM) y una contraseña que llega por SQL queda en `pg_stat_statements` y en el historial del editor.
* "Reset password" genera una contraseña nueva sin que pase por SQL, pero no funciona con un rol que no tiene ninguna. El procedimiento documentado es crear el rol con una contraseña descartable y `NOLOGIN`, resetearla y después habilitar el ingreso.
* Los roles son de cada rama de Neon, no de cada base.

## Opciones consideradas

### Opción A: dos roles; los permisos se dan en una migración de Alembic

* Pros: queda en el historial de migraciones, junto al esquema.
* Contras: una migración corre una sola vez. Una base restaurada de un respaldo, que se copia sin permisos ([ADR-0033](0033-respaldos-de-la-base.md)), queda en la última migración y sin los permisos, y ninguna migración vuelve a darlos. Un permiso dado a mano tampoco se corrige nunca.

### Opción B: dos roles; los permisos los aplica un paso idempotente después de cada migración

* Pros: cada despliegue deja los permisos exactamente como dice el código, también sobre tablas nuevas, después de restaurar y aunque alguien haya dado algo a mano. Es el modelo de "estado deseado" que usan las herramientas de infraestructura como código.
* Contras: un paso más en el despliegue, en Compose y en los chequeos locales.

### Opción C: rol de Neon con acceso de lectura y escritura (`neon roles create --access read_write`)

* Pros: sin código propio.
* Contras: los permisos quedan fuera del repositorio y no se pueden auditar ni probar en la CI. Tampoco cubre la auditoría append-only, que necesita quitar `UPDATE` y `DELETE` en dos tablas.

### Opción D: seguir con un solo rol

* Pros: nada que cambiar.
* Contras: es el riesgo que se quiere cerrar.

## Decisión

Opción B.

* **Dos conexiones.** `RINDE_MIGRATIONS_DATABASE_URL` es la del dueño del esquema: la usan solo Alembic y `python -m rinde.database_access`. `RINDE_DATABASE_URL` es la de `rinde_api`, con la que corre la API. Las migraciones no toman la de la API si falta la suya: no arrancan.
* **Permisos de `rinde_api`.** `USAGE` en el esquema `public`; `SELECT`, `INSERT`, `UPDATE` y `DELETE` en todas sus tablas; `USAGE` y `SELECT` en las secuencias. Sin `UPDATE` ni `DELETE` en `transaction_audit` y `transfer_audit`: la auditoría queda append-only también por permisos, además de por su disparador. El borrado en cascada al cerrar una cuenta ([ADR-0034](0034-borrar-la-cuenta-y-exportar-los-datos.md)) sigue funcionando porque PostgreSQL ejecuta las acciones de una clave foránea con los permisos del dueño de la tabla. En `alembic_version`, solo `SELECT`, que usa el respaldo.
* **Estado deseado.** El paso primero quita todo (`REVOKE ALL`) y después da exactamente lo anterior, en una sola transacción. Suma privilegios por defecto para que una tabla nueva nazca con lectura y escritura aunque la API arranque antes de que el paso vuelva a correr.
* **Sin poderes de más.** Si `rinde_api` tiene `SUPERUSER`, `CREATEROLE`, `CREATEDB`, `REPLICATION` o `BYPASSRLS`, o hereda de otro rol, el paso falla y el despliegue se frena.
* **Contraseña.** En local y en la CI, el paso la toma de `RINDE_DATABASE_URL` (`--set-password`) y la manda como verificador SCRAM, como `\password` de psql: no llega en claro al servidor. En producción se sigue el procedimiento de Neon: el rol nace con `NOLOGIN` y una contraseña al azar que nadie conoce; la verdadera la genera Neon; el ingreso se habilita a mano una sola vez. Sin `--set-password`, el paso no toca ni la contraseña ni el ingreso.
* **Respaldo.** El respaldo diario se conecta con `rinde_api`: leer es todo lo que necesita.

### Puesta en marcha en producción (una sola vez)

1. En el entorno `produccion` de GitHub, crear el secreto `RINDE_MIGRATIONS_DATABASE_URL` con la URL que hoy tiene `RINDE_DATABASE_URL` (la del dueño), en su forma `postgresql+psycopg://`.
2. Integrar el PR. El CD migra, crea `rinde_api` y le da sus permisos. La API sigue andando con la URL vieja.
3. Generar la contraseña con la CLI de Neon. La consola no sirve: su lista de **Roles** muestra solo los roles creados desde ella, y `rinde_api` nació por SQL. El ID del proyecto está en **Settings**, **General**:

   ```bash
   npx neonctl auth
   npx neonctl roles reset-password rinde_api --project-id <id del proyecto> --branch production
   ```

   La contraseña se imprime una sola vez: va directo al gestor de contraseñas.
4. En el editor SQL de Neon: `ALTER ROLE rinde_api LOGIN;`. Con `SELECT rolname, rolcanlogin, rolsuper, rolcreaterole FROM pg_roles WHERE rolname = 'rinde_api';` tiene que dar `t`, `f`, `f`.
5. Armar la URL de la API. Se parte de la del dueño, que da el botón **Connect** de Neon (rama, base y rol del dueño, con **Show password**), y se cambian tres cosas:
   * El principio, de `postgresql://` a `postgresql+psycopg://`. Neon la da sin el driver, y la API no arranca sin él: su configuración lo valida.
   * El usuario, de `rinde_owner` a `rinde_api`.
   * La contraseña, por la del paso 3.

   El host, la base y los parámetros quedan iguales. Antes de cargarla en ningún lado se prueba desde `backend/`; tiene que decir `rinde_api`. El comando la pide sin mostrarla y comprueba el driver, el rol y la lectura de una tabla:

   ```bash
   read -rs U && U="$U" uv run python -c "import os, psycopg; u = os.environ['U']; assert u.startswith('postgresql+psycopg://'), 'Falta +psycopg'; c = psycopg.connect(u.replace('postgresql+psycopg://', 'postgresql://', 1)); c.execute('SELECT 1 FROM users LIMIT 1'); print(c.execute('SELECT current_user').fetchone()[0])"
   ```
6. Cargarla como `RINDE_DATABASE_URL` en Render y en el entorno `produccion` de GitHub (la usa el respaldo): `gh secret set RINDE_DATABASE_URL --env produccion`.
7. Comprobar con `curl <web>/api/health/ready` que responde `"database":"ok"`, y en Neon, con `SELECT usename, count(*) FROM pg_stat_activity WHERE datname = current_database() GROUP BY usename`, que la API se conecta como `rinde_api` (la fila del dueño es el propio editor SQL). Si algo falla, se vuelve a poner en Render la URL del dueño, con `postgresql+psycopg://`, y la app sigue como antes.

Para rotar la contraseña se repiten los pasos 3, 5, 6 y 7.

Se hizo el 2026-12-15. El único tropiezo fue el del paso 5: una URL cargada en Render sin el driver frenó el arranque de la API. Por eso la URL se prueba antes de cargarla.

## Consecuencias

* Positivas:
  * Un atacante con el secreto de Render o con una inyección SQL lee y escribe filas, pero no borra tablas, no apaga la auditoría, no crea roles y no saltea permisos.
  * Toda la suite de tests de integración corre con `rinde_api`: si la API necesita un permiso que no tiene, falla la CI y no producción. Un test comprueba además que los tests corren con ese rol y no con un superusuario, y otro que el entorno de Compose se conecta solo como `rinde_api`.
  * Un permiso dado a mano no sobrevive al próximo despliegue.
* Negativas / costos aceptados:
  * Dos secretos de base en vez de uno, y una variable más en `.env` (`POSTGRES_API_PASSWORD`).
  * La puesta en marcha y la rotación en producción tienen pasos manuales en Neon: es lo que permite que la contraseña no pase por SQL.
  * `rinde_api` puede borrar filas de casi todas las tablas, porque la API lo necesita (cerrar una cuenta, la demo, los intentos viejos). Lo acotan los filtros por usuario y el respaldo diario.
* Riesgos y cómo se mitigan:
  * Que el CD falle porque falta `RINDE_MIGRATIONS_DATABASE_URL`. El paso lo dice con un mensaje y no despliega nada: la API sigue con la versión anterior.
  * Que el respaldo corra entre los pasos 2 y 5 con la URL vieja. Sigue funcionando, porque esa URL es la del dueño.

## Supuestos y datos faltantes

* Confirmado el 2026-12-15: el dueño que crea Neon puede crear roles por SQL, porque hereda `CREATEROLE` de `neon_superuser`. El CD creó `rinde_api` sin errores.
* Confirmado el 2026-12-15: la consola de Neon no lista los roles creados por SQL, así que no ofrece "Reset password" para ellos. La CLI sí lo hace.

## Referencias

* https://neon.com/docs/manage/roles
* https://www.postgresql.org/docs/18/ddl-priv.html
* https://www.postgresql.org/docs/18/sql-alterdefaultprivileges.html
* https://www.postgresql.org/docs/18/sql-createrole.html
* https://cheatsheetseries.owasp.org/cheatsheets/Database_Security_Cheat_Sheet.html
