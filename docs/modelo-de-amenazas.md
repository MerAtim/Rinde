# Modelo de amenazas

* **Fecha:** 2026-11-22
* **Método:** STRIDE por elemento del diagrama de flujo de datos (Microsoft Threat Modeling), con las cuatro preguntas del Threat Modeling Manifesto: qué construimos, qué puede salir mal, qué hacemos al respecto y si lo hicimos bien.
* **Revisión:** con cada ADR que cambie un límite de confianza, y cada tres meses junto con el ensayo de restauración de los respaldos ([docs/respaldos.md](respaldos.md)).

Cada amenaza dice con qué se mitiga y dónde está la evidencia: un archivo, un test o un ADR. Lo que no se mitiga figura como riesgo aceptado, con su motivo.

## Qué construimos

Rinde es una app de finanzas personales. Cada persona carga sus cuentas, movimientos, presupuestos e importaciones de su banco. No hay datos compartidos entre personas, salvo las cotizaciones y el IPC, que son públicos y los mismos para todos.

```mermaid
flowchart LR
  subgraph internet["Internet: no confiable"]
    persona["Persona en el navegador"]
    atacante["Atacante"]
  end
  subgraph cloudflare["Cloudflare"]
    worker["Worker<br/>archivos estáticos y proxy de /api"]
  end
  subgraph render["Render"]
    api["API FastAPI<br/>contenedor sin root"]
    pdf["Lector de PDF<br/>proceso aislado"]
  end
  subgraph neon["Neon"]
    base[("PostgreSQL")]
  end
  subgraph github["GitHub"]
    ci["Actions: CI, CD y respaldo"]
    artefactos[("Respaldos cifrados<br/>90 días")]
  end
  fuentes["Fuentes públicas<br/>dólar, Bitcoin, IPC, Pwned Passwords"]
  trazas["Grafana Cloud<br/>trazas"]

  persona -- "HTTPS, cookie de sesión" --> worker
  atacante -. "directo al origen" .-> api
  worker -- "HTTPS + secreto de origen" --> api
  api --> pdf
  api -- "TLS" --> base
  api -- "HTTPS con timeout" --> fuentes
  api -- "OTLP por HTTPS, lista blanca" --> trazas
  ci -- "migraciones y despliegue" --> api
  ci -- "pg_dump cifrado" --> artefactos
  ci -- "lee para respaldar" --> base
```

Límites de confianza: entre internet y Cloudflare, entre Cloudflare y Render (el origen de Render es alcanzable desde internet), entre la API y la base, entre la API y cada tercero, y entre GitHub Actions y producción.

### Activos

| Activo | Por qué importa |
| --- | --- |
| Datos financieros de cada persona | Son privados; una fuga o un cambio ajeno es el peor resultado posible |
| Credenciales: contraseña, código de recuperación, token de sesión, secreto de la verificación en dos pasos | Dan acceso a todo lo anterior |
| Integridad de los montos y del historial | Un monto alterado sin rastro rompe la confianza en la app |
| Secretos de despliegue: URL de la base, secreto de origen, clave de la verificación en dos pasos, tokens de Cloudflare, Render y Grafana Cloud, clave de la GitHub App | Dan control de producción |
| Clave privada de los respaldos | Abre cualquier respaldo; se guarda fuera del repositorio y fuera de GitHub |
| Disponibilidad | Importa, pero menos que lo anterior: Rinde no mueve dinero |

### Quién puede atacar

* **Anónimo en internet:** prueba contraseñas, escanea el origen, manda archivos armados.
* **Persona con cuenta propia, incluida una demo:** intenta llegar a datos de otra cambiando identificadores (IDOR).
* **Sitio malicioso** que la persona visita con la sesión abierta: CSRF, clickjacking.
* **Tercero comprometido:** una fuente de cotizaciones que responde datos falsos o una dependencia publicada con código malicioso.
* **Quien obtenga un secreto** de despliegue o acceso a la cuenta de GitHub.

Fuera del modelo: un proveedor de infraestructura comprometido (Cloudflare, Render, Neon, GitHub) y el dispositivo de la persona comprometido.

## Qué puede salir mal y qué hacemos

S: suplantación. T: manipulación. R: repudio. I: revelación de información. D: denegación de servicio. E: elevación de privilegios.

### Navegador y frontend

| | Amenaza | Control | Evidencia |
| --- | --- | --- | --- |
| T, E | XSS: un script ajeno lee datos o actúa con la sesión | CSP `script-src 'self'` sin `unsafe-inline` ni `unsafe-eval`; React escapa por defecto; la cookie es `HttpOnly` | `frontend/public/_headers`, [ADR-0010](adr/0010-excepciones-de-la-csp.md) |
| S | CSRF: otro sitio dispara una acción con la cookie | `SameSite=Strict` y encabezado `X-Requested-With` obligatorio en todo lo que cambia estado; sin CORS | `shared/api/csrf.py`; `tests/api/test_csrf.py` recorre todas las rutas |
| T | Clickjacking | `frame-ancestors 'none'` y `X-Frame-Options: DENY` | `frontend/public/_headers` |
| I | Datos financieros en una caché compartida | El Worker agrega `Cache-Control: no-store` a toda respuesta de la API | `frontend/worker/proxy.ts` |
| I | Degradación a HTTP | HSTS de un año y cookie con prefijo `__Host-` (exige `Secure`) | `_headers`, `auth/api/cookies.py` |

### Del navegador a la API, por el Worker

| | Amenaza | Control | Evidencia |
| --- | --- | --- | --- |
| S | Llamar directo a Render e inventar la dirección de origen para esquivar los límites | La API rechaza todo pedido sin el secreto que agrega el Worker, comparado en tiempo constante; se aceptan dos secretos para rotar sin cortar | `shared/api/origin.py`, `tests/api/test_origin.py`, [ADR-0032](adr/0032-secreto-entre-worker-y-api.md) |
| S | Inventar la cabecera con la dirección de origen en un pedido que sí pasa por el Worker | El Worker la pisa con la dirección que informa Cloudflare, o la borra si no hay ninguna | `frontend/worker/proxy.ts`, `frontend/worker/proxy.test.ts`, [ADR-0051](adr/0051-direccion-del-visitante-desde-el-worker.md) |
| I | El secreto de origen se filtra | Es un secreto del Worker (`wrangler secret`) y una variable de entorno de Render, nunca está en el repositorio; el escaneo de secretos corre en cada cambio | `frontend/worker/index.ts`, job "Escaneo de secretos" en `ci.yml` |

### API: autenticación y sesiones

| | Amenaza | Control | Evidencia |
| --- | --- | --- | --- |
| S | Fuerza bruta contra una cuenta | 10 fallas en 15 minutos bloquean la cuenta (NIST SP 800-63B-4) | `auth/application/sessions.py` |
| S | Rociado de contraseñas contra muchas cuentas | 30 fallas por dirección en 15 minutos; registro y demo también limitados por dirección. En IPv6 se cuenta por bloque /64, para que rotar direcciones de una misma conexión no los esquive | `auth/application/rate_limits.py`, `tests/api/test_rate_limits.py` |
| S | Contraseñas débiles o filtradas | Mínimo de 15 caracteres y consulta a Pwned Passwords por k-anonimato, con relleno | `auth/domain/password_policy.py`, `auth/infrastructure/pwned_passwords.py`, [ADR-0007](adr/0007-autenticacion.md) |
| S | Contraseña robada o reutilizada en otro sitio | Verificación en dos pasos opcional con TOTP (RFC 6238); los códigos comparten los topes de la contraseña | `auth/domain/totp.py`, `auth/application/two_factor.py`, `tests/unit/auth/test_two_factor.py`, [ADR-0038](adr/0038-verificacion-en-dos-pasos.md) |
| S | Adivinar el código teniendo la contraseña, despacio para esquivar el tope de 15 minutos | 20 códigos equivocados en 24 horas frenan la verificación de esa cuenta; un candado por cuenta impide pasarse con pedidos simultáneos | `auth/application/two_factor.py`, `tests/integration/test_auth_repositories.py`, [ADR-0050](adr/0050-tope-diario-del-segundo-factor.md) |
| S | Reusar un código de la app que alguien vio o interceptó | Cada código vale una sola vez: un `UPDATE` condicional marca el paso usado, y de dos pedidos simultáneos gana uno | `auth/infrastructure/repositories.py`, `tests/integration/test_auth_repositories.py` |
| I | Robo de la base o de un respaldo revela los secretos de la verificación | Cifrados con AES-256-GCM, atados a su cuenta, con una clave que vive solo en una variable de entorno; la exportación no los incluye | `auth/infrastructure/secret_cipher.py`, `tests/unit/auth/test_secret_cipher.py`, [ADR-0038](adr/0038-verificacion-en-dos-pasos.md) |
| I | Saber si una cuenta existe | Mismo error y mismo trabajo (una verificación Argon2) exista o no | `auth/application/login.py`, `tests/unit/auth/test_use_cases.py` |
| I | Robo de la base revela contraseñas o sesiones | Argon2id con los parámetros de OWASP; la base guarda el SHA-256 del token, nunca el token | `auth/infrastructure/argon2_hasher.py`, `auth/application/sessions.py` |
| S | Sesión robada o vieja | Token opaco de 256 bits, vence a los 30 días, se revoca al cerrar sesión y todas al recuperar la cuenta | `auth/application/session_access.py`, `auth/application/recover.py` |
| E | Borrar una cuenta con una sesión ajena olvidada abierta | El borrado pide la contraseña, con los mismos topes que el inicio de sesión | `auth/application/delete_account.py`, [ADR-0034](adr/0034-borrar-la-cuenta-y-exportar-los-datos.md) |
| E | Activar o apagar la verificación en dos pasos con una sesión ajena | Activarla pide la contraseña y un código de la app; apagarla, la contraseña y un código; al activarla se cierran las demás sesiones | `auth/application/two_factor.py`, [ADR-0038](adr/0038-verificacion-en-dos-pasos.md) |
| R | Un ataque pasa sin dejar rastro | Registro de eventos de seguridad con el vocabulario de OWASP | `shared/infrastructure/security_log.py`, [ADR-0035](adr/0035-registro-de-eventos-de-seguridad.md) |

### API: datos de cada persona

| | Amenaza | Control | Evidencia |
| --- | --- | --- | --- |
| E, I | IDOR: leer o cambiar recursos de otra persona con su identificador | Toda consulta filtra por el usuario de la sesión; un recurso ajeno responde 404, igual que uno inexistente | `tests/api/test_authorization.py` recorre todas las rutas, [ADR-0009](adr/0009-modelo-de-cuentas.md) |
| T | Montos mal calculados o redondeados | `Decimal` y `NUMERIC`, nunca `float`; el frontend no hace cuentas | [ADR-0002](adr/0002-representacion-de-dinero-y-cotizaciones.md), `shared/domain/money.py` |
| T | Un reintento duplica un movimiento | `Idempotency-Key` en los POST que crean dinero | `transactions/api/router.py`, `installments.py`, `recurring.py`, `budgets/api/router.py` |
| R | Un cambio en un movimiento no deja rastro | Log de auditoría append-only, con triggers que impiden modificarlo o borrarlo | migraciones `0004`, `0005` y `0018` |
| T | Inyección SQL | Solo consultas parametrizadas de SQLAlchemy; CodeQL en cada cambio | `codeql.yml` |
| I | Una respuesta de error revela detalles internos | Errores como códigos estables, sin trazas ni mensajes traducidos | `shared/api/errors.py` |
| I | Exportar los datos deja una copia en el camino | La descarga va con `Cache-Control: no-store` | `privacy/api/router.py`, [ADR-0034](adr/0034-borrar-la-cuenta-y-exportar-los-datos.md) |

### API: archivos importados

| | Amenaza | Control | Evidencia |
| --- | --- | --- | --- |
| D | Un cuerpo enorme agota la memoria | Tope del cuerpo, contado byte a byte aunque falte `Content-Length` | `shared/api/body_limit.py` |
| D, E | Un PDF armado (bomba de descompresión, parser vulnerable) tumba o toma el servidor | Se lee en un proceso aparte, con tope de memoria, CPU y tiempo | [ADR-0031](adr/0031-pdf-en-proceso-aislado.md), `tests/unit/imports/test_sandbox.py` |
| T | Un CSV o un PDF con datos malformados | Cada línea se valida; lo que no se entiende se informa, no se adivina; nada se guarda sin la vista previa | [ADR-0023](adr/0023-modelo-de-importacion.md) |

### Terceros: cotizaciones, IPC y Pwned Passwords

| | Amenaza | Control | Evidencia |
| --- | --- | --- | --- |
| T | Una fuente responde datos falsos o malformados | La respuesta se valida como entrada no confiable; varias fuentes en cadena | `rates/infrastructure/sources.py`, [ADR-0016](adr/0016-fuentes-de-cotizaciones.md) |
| D | Una fuente no responde y cuelga la API | Timeout, reintento con espera exponencial y la siguiente fuente de la cadena | `shared/infrastructure/http.py`, `rates/application/providers.py` |

### Terceros: trazas

| | Amenaza | Control | Evidencia |
| --- | --- | --- | --- |
| I | Una traza lleva datos personales o financieros al servicio de observabilidad | Lista blanca de atributos: sin consulta de la URL, IP, navegador, URL de llamadas externas, mensaje de excepciones ni valores SQL; apagado si no hay destino | `shared/infrastructure/telemetry.py`, `tests/unit/shared/test_telemetry.py`, `tests/integration/test_telemetry.py`, [ADR-0042](adr/0042-trazas-con-opentelemetry.md) |
| I | El token de Grafana se filtra | Solo escribe trazas; está en `OTEL_EXPORTER_OTLP_HEADERS` en Render, la configuración rechaza credenciales en la URL y se revoca al instante | `config.py`, [docs/trazas.md](trazas.md) |
| T | Alguien manda un `traceparent` para colgar pedidos de su propia traza o forzar el muestreo | La API no lee ni propaga contexto de traza | `test_incoming_trace_context_is_ignored` |
| D | El servicio de trazas no responde y frena la API | Exportación por lotes en otro hilo, con tiempo límite; si falla, las trazas se pierden y la API sigue | [ADR-0042](adr/0042-trazas-con-opentelemetry.md) |
| D | La API falla, se pone lenta o se cae y nadie se entera | Alarmas por email en Grafana Cloud: errores 5xx y lentitud sobre las métricas de las trazas, y un chequeo externo cada 5 minutos | [ADR-0044](adr/0044-alertas-operativas.md), [docs/alertas-operativas.md](alertas-operativas.md) |

### Base de datos

| | Amenaza | Control | Evidencia |
| --- | --- | --- | --- |
| T | Datos inconsistentes por un error del código | Restricciones en la base (FK, CHECK, UNIQUE) y operaciones de varias filas en una transacción | migraciones en `backend/migrations` |
| I | Tráfico interceptado | Neon exige TLS en toda conexión | documentación de Neon |
| E | Una inyección SQL o el secreto de la API cambian el esquema o apagan la auditoría | La API se conecta con `rinde_api`, que solo lee y escribe filas, sin `UPDATE` ni `DELETE` en la auditoría; las migraciones usan otro rol, cuyo secreto Render no tiene; cada despliegue vuelve a aplicar esos permisos y frena si el rol tiene atributos de administración | [ADR-0037](adr/0037-rol-de-la-base-para-la-api.md), `backend/tests/integration/test_database_access.py`, toda la suite de integración corre con ese rol |
| D | Pérdida de la base | Respaldo diario fuera de Neon, cifrado con una clave pública, restaurado en una base vacía antes de guardarse; ensayo de restauración cada tres meses | [ADR-0033](adr/0033-respaldos-de-la-base.md), [docs/respaldos.md](respaldos.md) |

### CI/CD y cadena de suministro

| | Amenaza | Control | Evidencia |
| --- | --- | --- | --- |
| T | Una acción de terceros cambia de código | Fijadas por SHA completo; Dependabot las actualiza | `.github/workflows` |
| E | Un workflow con más permisos de los necesarios | `contents: read` por defecto y permisos por job | `.github/workflows` |
| E | Inyección de comandos con datos del evento | Los datos del evento pasan por `env:`, nunca dentro de `run:` | `.github/workflows` |
| T | Una dependencia con una vulnerabilidad conocida | Auditoría diaria de Python, npm y las imágenes; si aparece algo, se abre un issue solo; Trivy frena el despliegue con hallazgos altos; cada imagen lleva su SBOM firmado, para saber al instante si una vulnerabilidad nueva la alcanza | `auditoria.yml`, `cd.yml`, [ADR-0043](adr/0043-sbom-y-firma-de-la-imagen.md) |
| T | Una imagen cambiada en el registro, o construida fuera del CD, llega a producción | Cada imagen se firma con Sigstore sobre su digest, con procedencia SLSA; antes de migrar, el CD verifica que la firmó `cd.yml`, desde `main`, con el mismo commit y en un runner de GitHub, y despliega ese mismo digest | [ADR-0043](adr/0043-sbom-y-firma-de-la-imagen.md), `cd.yml` |
| I | Un secreto subido al repositorio | Escaneo de secretos con gitleaks en cada cambio, y protección contra pushes de GitHub | `ci.yml` |
| T | Un cambio entra sin revisión ni pruebas | `main` protegida: solo por PR con la CI en verde; Dependabot integra solo parches | [ADR-0004](adr/0004-estrategia-de-ramas.md), [ADR-0015](adr/0015-auto-merge-de-dependabot.md) |
| T | La clave de la App de versiones se filtra y alguien escribe en el repositorio | La App se instala solo en este repositorio; su clave vive en el entorno `versiones`, que solo se entrega a `main`; el PR de versión pasa por la misma regla de `main` | [ADR-0048](adr/0048-versiones-con-release-please.md) |
| I | Un respaldo descargado por quien no debe | Cifrado con GPG; la clave privada no está en GitHub | [ADR-0033](adr/0033-respaldos-de-la-base.md) |
| D | Se pierde la clave privada de los respaldos y no se pueden abrir | Está en un gestor de contraseñas y en una segunda copia fuera de línea, guardada en otro lugar; la segunda se probó descifrando con ella y se vuelve a probar una vez por año | [ADR-0033](adr/0033-respaldos-de-la-base.md), [docs/respaldos.md](respaldos.md#probar-la-segunda-copia) |
| I | La clave de Render de las alertas se filtra y expone el registro | Clave de solo lectura y de un solo espacio de trabajo, en el entorno `produccion` (solo `main`); el trabajo que la usa no puede escribir en el repositorio; se revoca al instante | [ADR-0040](adr/0040-alertas-de-seguridad.md), `alertas-de-seguridad.yml` |
| I | Una alerta publica datos personales en el repositorio público | El informe lleva solo conteos; un test verifica que no salgan direcciones ni cuentas | [ADR-0040](adr/0040-alertas-de-seguridad.md) |

## Riesgos aceptados y pendientes

Ordenados por prioridad. Cada uno dice por qué se acepta hoy y qué lo cerraría.

1. **Las alertas llegan con hasta una hora de demora.** Un workflow lee el registro cada hora y avisa en un issue si algo pasa su umbral ([ADR-0040](adr/0040-alertas-de-seguridad.md)). GitHub puede demorar las corridas por horas; cada corrida revisa desde la última que leyó bien, hasta 48 horas para atrás. Render guarda el registro solo 7 días ([ADR-0035](adr/0035-registro-de-eventos-de-seguridad.md)). **Lo cierra:** reenviar el registro a un recolector con alertas en minutos y retención más larga.
2. **El tope diario de códigos no es un máximo de fallas consecutivas.** Quien ya tiene la contraseña de una cuenta con la verificación en dos pasos puede probar 20 códigos por día: un 0,006 % diario de acertar, cerca de un 2 % si lo sostiene un año. NIST SP 800-63B-4 pide no admitir más de 100 fallas consecutivas, y a ese ritmo se pasan en cinco días. No se bloquea hasta recuperar la cuenta porque quien tiene la contraseña podría dejar afuera al titular para siempre, y Rinde no tiene email para ofrecerle otra salida. Llegar al tope dispara una alerta con el primer pedido frenado ([ADR-0050](adr/0050-tope-diario-del-segundo-factor.md)). La verificación es opcional: sin ella, la contraseña sigue siendo el único factor, como admite NIST con los controles de [ADR-0007](adr/0007-autenticacion.md). **Lo cierra:** llaves de acceso, que además resisten el phishing, cuando haya dominio propio.
3. **Sin límite de pedidos para quien ya tiene sesión.** Una cuenta propia puede pedir mucho. Los topes de cuerpo y de PDF acotan lo más caro, y Cloudflare filtra el volumen. **Lo cierra:** un límite por usuario en los endpoints costosos.
4. **Si Pwned Passwords no responde, se omite el control** y queda en el registro. Se prefiere no frenar un registro por un tercero; la contraseña igual cumple los 15 caracteres. **Lo cierra:** nada por ahora, es una decisión.
5. **Una sola instancia gratuita en Render.** Un ataque de volumen que pase Cloudflare la satura ([ADR-0005](adr/0005-hosting-gratuito.md)). Para que no se duerma, el Worker la llama cada 10 minutos, lo que depende de que Render siga admitiendo ese uso del plan gratuito; si su borde vuelve a pedir un desafío, la app queda sin servicio hasta que se levante ([ADR-0036](adr/0036-mantener-despierta-la-api.md)). Se acepta porque Rinde no mueve dinero. **Lo cierra:** una instancia paga.
6. **Una sola persona puede abrir los respaldos.** Que se pierda la clave privada ya está mitigado con una segunda copia fuera de línea. Queda que, si esa persona no está disponible, nadie más puede restaurar. Se acepta porque Rinde lo opera una sola persona. **Lo cierra:** una segunda persona de confianza con acceso a la clave y a su frase de contraseña.
7. **La imagen se firma en el mismo job que la construye** (nivel 2 de SLSA, no 3). Un paso comprometido de ese job podría firmar algo propio. El job corre solo en `main`, con acciones fijadas por SHA, y la verificación exige ese workflow y ese commit ([ADR-0043](adr/0043-sbom-y-firma-de-la-imagen.md)). **Lo cierra:** construir y firmar en un workflow reutilizable aislado.
8. **Ningún cambio lo revisa una segunda persona.** Rinde lo desarrolla una sola persona, y GitHub no permite aprobar un PR propio. Por eso `main` no exige aprobaciones ni revisión de `CODEOWNERS`. OpenSSF Scorecard lo marca en `Code-Review` (0) y en `Branch-Protection` (4). El resto de la protección sí está activa: solo se entra por PR, con la CI en verde y la rama al día, sin push forzado ni borrado, y sin excepciones para la administración ([ADR-0004](adr/0004-estrategia-de-ramas.md)). Cada PR pasa por CodeQL, la auditoría de dependencias, Trivy, gitleaks y las pruebas. **Lo cierra:** sumar al menos una persona con permiso de revisión y exigir una aprobación.
9. **Quien tiene un bloque IPv6 más grande que un /64 puede rotar entre bloques** y esquivar los límites por dirección. Algunos proveedores entregan un /56 o un /48. Se acepta porque agrupar más juntaría a personas de conexiones distintas, y el límite por cuenta no depende de la dirección. **Lo cierra:** sumar un tope más alto por /56 y por /48, si el registro de seguridad muestra que se usa.

### Otros chequeos de Scorecard por debajo de 10

* **`Contributors` (0):** mide cuántas organizaciones aportan código. Con una sola persona no hay forma de subirlo.
* **`CII-Best-Practices`:** Rinde tiene la insignia passing de OpenSSF Best Practices, con la justificación pública de cada criterio ([bestpractices.dev](https://www.bestpractices.dev/projects/18496)). Scorecard le da 5 a passing y reserva el 7 y el 10 para silver y gold, que piden, entre otras cosas, más de una persona en el proyecto y revisión de cada cambio por otra, lo mismo que el riesgo 8.
* **`Fuzzing`:** los lectores de la importación, la entrada menos confiable, tienen fuzzing continuo con Atheris, guiado por la cobertura: dos minutos en cada cambio y quince por semana. Corre con Python 3.14 porque Atheris todavía no soporta 3.15; el dominio que prueba es el mismo código que corre en producción ([ADR-0049](adr/0049-fuzzing-con-atheris.md)). Se suma a las pruebas de propiedades con Hypothesis, que ya encontraron dos fallas con montos enormes ([ADR-0047](adr/0047-tope-de-montos-guardados.md)). El parser de los PDF, que es de terceros y no se fuzzea, corre aislado con topes de memoria, CPU y tiempo ([ADR-0031](adr/0031-pdf-en-proceso-aislado.md)).
* **`Signed-Releases`:** cada Release lleva el código fuente empaquetado y su firma de Sigstore, con la procedencia SLSA adentro ([ADR-0048](adr/0048-versiones-con-release-please.md)). Scorecard reserva el 10 para la procedencia en un archivo `.intoto.jsonl` aparte; se acepta la nota que dé, porque la firma ya se verifica con `gh attestation verify`. Lo que se despliega, la imagen, va firmada por su lado ([ADR-0043](adr/0043-sbom-y-firma-de-la-imagen.md)).

## Cómo sabemos que funciona

* Los controles de la API tienen tests que fallan si se rompen. Los de alcance global (CSRF, IDOR y control de origen) recorren todas las rutas en lugar de una lista escrita a mano.
* CodeQL, la auditoría de dependencias, Trivy y gitleaks corren solos.
* OpenSSF Scorecard revisa cada semana las prácticas de la cadena de suministro (acciones fijadas, permisos, protección de main, firmas) y publica el puntaje.
* Cada despliegue verifica las firmas de la imagen antes de tocar la base; si no coinciden, frena ([ADR-0043](adr/0043-sbom-y-firma-de-la-imagen.md)).
* Grafana Cloud avisa por email si la API da errores, se pone lenta o no responde ([docs/alertas-operativas.md](alertas-operativas.md)).
* El registro de seguridad se revisa solo cada hora, y si no se puede leer también se avisa ([docs/alertas-de-seguridad.md](alertas-de-seguridad.md)).
* Los respaldos se restauran antes de guardarse, y el ensayo trimestral prueba la guía completa.
* Las vulnerabilidades se reportan en privado según [SECURITY.md](../SECURITY.md).
