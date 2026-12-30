# Respaldos de la base

Todos los días, el workflow [Respaldo de la base](../.github/workflows/respaldo.yml) copia la base de producción, prueba que la copia se restaura en una base vacía, la cifra y la guarda 90 días como artefacto de GitHub Actions. Por qué así y no de otra forma: [ADR-0033](adr/0033-respaldos-de-la-base.md).

Este documento dice cómo abrir y restaurar una copia. Conviene tenerlo ensayado antes de necesitarlo: un respaldo que nunca se restauró no está probado.

## La clave

La copia se cifra con OpenPGP, con una clave pública que está en [.github/respaldo/clave-publica.asc](../.github/respaldo/clave-publica.asc). La CI solo puede cifrar. Para descifrar hace falta la clave privada, que **nunca** entra al repositorio ni a GitHub.

Si se pierde la clave privada, las copias guardadas no se pueden abrir. Si se filtra, quien la tenga puede leer las copias de los últimos 90 días. Por eso:

* La clave privada vive en un gestor de contraseñas y en una segunda copia fuera de línea, guardada en otro lugar.
* La clave tiene frase de contraseña: un archivo robado no alcanza. La frase se guarda aparte de las dos copias; junto a la clave, no protege nada.

### Generarla (una sola vez)

En Git Bash, que ya trae `gpg`:

```bash
gpg --quick-gen-key "Rinde respaldo" future-default default never
gpg --armor --export "Rinde respaldo" > .github/respaldo/clave-publica.asc
gpg --armor --export-secret-keys "Rinde respaldo" > rinde-respaldo-privada.asc
```

El primer comando pide la frase de contraseña. El segundo deja la clave pública en el repositorio. El tercero exporta la privada: se guarda en el gestor de contraseñas y el archivo se borra.

### Probar la segunda copia

Una vez por año, y cada vez que cambia la clave, porque los medios de almacenamiento fallan con el tiempo. Se prueba en un llavero vacío y descartable: así se sabe que alcanza con la copia, sin ayuda de la clave que ya está en la máquina. En Git Bash, desde la raíz del repositorio:

```bash
PRUEBA=$(mktemp -d)
gpg --homedir "$PRUEBA" --batch --import <ruta de la copia>/rinde-respaldo-privada.asc
echo "la copia funciona" | gpg --homedir "$PRUEBA" --encrypt --recipient-file .github/respaldo/clave-publica.asc > "$PRUEBA/m.gpg"
gpg --homedir "$PRUEBA" --decrypt "$PRUEBA/m.gpg"
```

El último comando pide la frase de contraseña, que se escribe leyéndola de donde está guardada, y tiene que mostrar `la copia funciona`. Al terminar se borra el llavero de prueba:

```bash
gpgconf --homedir "$PRUEBA" --kill all
rm -rf "$PRUEBA"
```

| Fecha | Resultado |
| --- | --- |
| 2026-12-30 | La segunda copia se importó en un llavero vacío y descifró un mensaje cifrado con la clave pública del repositorio. |

### Cambiarla

Si la privada se filtró o se perdió, se genera una nueva, se reemplaza `clave-publica.asc` por PR, se rehacen y se prueban las dos copias, y se corre el workflow a mano. Si se filtró, las copias viejas cifradas con ella se borran desde la pestaña Actions.

### La otra clave: la de la verificación en dos pasos

Los secretos de la verificación en dos pasos van cifrados dentro de la base, con `RINDE_TWO_FACTOR_KEY`, una variable de entorno de Render ([ADR-0038](adr/0038-verificacion-en-dos-pasos.md)). Esa clave **no** está en las copias. Una base restaurada solo sirve completa con la misma clave: con otra, quien tenga la verificación activa no puede entrar hasta usar su código de recuperación, que la apaga. Por eso la clave también se guarda en el gestor de contraseñas, junto a la privada de los respaldos.

## Restaurar

### 1. Descargar una copia

Desde la pestaña Actions, en una corrida de "Respaldo de la base", o con la CLI:

```bash
gh run list --workflow respaldo.yml --status success --limit 5
gh run download <id de la corrida> --name rinde-AAAA-MM-DD.dump.gpg --dir respaldo
```

Cada artefacto se llama como su archivo, `rinde-AAAA-MM-DD.dump.gpg`, con la fecha de la copia en UTC.

### 2. Descifrar

```bash
gpg --output rinde.dump --decrypt respaldo/rinde-AAAA-MM-DD.dump.gpg
```

Si la clave privada no está en el llavero, primero `gpg --import rinde-respaldo-privada.asc`. El archivo descifrado tiene datos reales: no se commitea, no se sube a ningún lado y se borra al terminar.

### 3. Restaurar en una base nueva

Nunca sobre la base en uso: primero en una base nueva, y se cambia cuando está verificada. El servidor de destino y el `pg_restore` tienen que ser de la misma versión menor que la base de origen o de una más nueva: desde la 18.7, cada columna nueva guarda una opción interna (`pg_attver`) que una 18.6 rechaza con `unrecognized parameter`. En Neon, una base nueva dentro del mismo proyecto o un proyecto nuevo, con la URL de conexión directa (la que no dice `-pooler`).

```bash
docker run --rm -i postgres:18-alpine pg_restore \
  --exit-on-error --single-transaction --no-owner --no-acl \
  --dbname="postgresql://<usuario>:<contraseña>@<host>/<base>?sslmode=require" < rinde.dump
```

### 4. Volver a aplicar las bajas

Una cuenta borrada por su dueño después de la fecha de la copia vuelve a aparecer en la base restaurada, y tiene que borrarse de nuevo (ADR-0034). La lista de bajas está en la tabla `account_deletions`: se copia de la base en uso si todavía se puede leer, y si no, de la copia más reciente. Con `psql` conectado a la base restaurada:

```sql
CREATE TEMP TABLE bajas (LIKE account_deletions);
\copy bajas FROM 'bajas.csv' CSV
INSERT INTO account_deletions SELECT * FROM bajas ON CONFLICT DO NOTHING;
DELETE FROM users WHERE id IN (SELECT user_id FROM account_deletions);
```

`bajas.csv` sale de la base de origen con `\copy account_deletions TO 'bajas.csv' CSV`. Tiene solo identificadores y fechas, sin datos personales.

### 5. Dar los permisos de la API

La copia viaja sin permisos (`--no-acl`), así que `rinde_api`, el rol de la API, todavía no puede leer la base restaurada ([ADR-0037](adr/0037-rol-de-la-base-para-la-api.md)). Desde `backend/`, con la URL del dueño de la base nueva:

```bash
RINDE_MIGRATIONS_DATABASE_URL='postgresql+psycopg://<dueño>:<contraseña>@<host>/<base>?sslmode=require' \
  uv run python -m rinde.database_access
```

En Neon los roles son de cada rama: si la base nueva está en la misma rama, `rinde_api` ya existe y conserva su contraseña. Si está en otro proyecto o en otra rama sin ese rol, el comando lo crea sin ingreso, y hay que seguir los pasos 3 y 4 de la puesta en marcha del ADR-0037 (resetear la contraseña con la CLI de Neon y habilitar el ingreso).

### 6. Verificar y cambiar

* `SELECT version_num FROM alembic_version` da la misma migración que dice el log del workflow para esa copia.
* Se entra a la app con una cuenta conocida y se ven sus movimientos. Si esa cuenta tiene la verificación en dos pasos, el código de la app tiene que funcionar: prueba que `RINDE_TWO_FACTOR_KEY` es la misma.

Si está bien, se cambian las URLs por las de la base restaurada: `RINDE_DATABASE_URL` (con `rinde_api`) en Render y en el entorno `produccion` de GitHub, y `RINDE_MIGRATIONS_DATABASE_URL` (con el dueño) en ese mismo entorno. Las dos empiezan con `postgresql+psycopg://`, no con el `postgresql://` que da Neon: sin el driver la API no arranca. Antes de cargarlas se prueban como dice el paso 5 de la puesta en marcha del ADR-0037. Después se vuelve a desplegar.

## Ensayos

Se ensaya la restauración completa, pasos 1 a 6 contra una base descartable, al menos una vez por trimestre y cada vez que cambia la clave.

| Fecha | Copia usada | Resultado |
| --- | --- | --- |
| 2026-11-21 | `rinde-2026-11-21.dump.gpg` (corrida 44954517155) | Descargada y descifrada con la clave privada; restaurada sin errores en un PostgreSQL 18.7 descartable, en la migración 0020. Sin el paso de entrar a la app: el destino fue local, no un despliegue. |
