# Roadmap

Cada fase es un corte vertical desplegable. No se empieza una fase con la anterior a medias.

## Fase 0: esqueleto andante (desplegado desde el día 1)
* [x] Scaffolding backend (uv, FastAPI, SQLAlchemy, Alembic) y frontend (Vite, React, TS)
* [x] Docker Compose: api, db, web; healthchecks; imágenes multi-stage sin root
* [x] Validación de mensajes de commit: hook local `commit-msg` y job de CI con el mismo script
* [x] Escaneo de secretos en CI (gitleaks) y Dependabot para las acciones
* [x] CI: ruff, mypy, import-linter, pytest, tsc, eslint, vitest, pip-audit, npm audit, escaneo de imágenes
* [x] Hooks locales con los mismos scripts que la CI: `pre-commit` rápido sobre lo
  que cambió y `pre-push` con todos los chequeos de código (ADR-0012)
* [x] Base de datos de tests declarada en `docker-compose.yml` (perfil `test`), para
  que los tests de integración y `alembic check` salgan del repositorio
* [x] Pruebas de extremo a extremo en navegador (Playwright) sobre el build de
  producción, con la invariante de que la navegación no se recorta (ADR-0013)
* [x] Protección de `main`: PR obligatorio, CI en verde, historial lineal
* [x] Estrategia de ramas con nombres en español, validada en hook y en CI (ADR-0004)
* [x] CD: al mergear a `main`, build de imágenes, migraciones, despliegue y smoke test automáticos
* [x] Tipos TS generados desde OpenAPI, con verificación de desvíos en CI
* [x] i18n base (es/en) y selector de idioma
* [x] Deploy del "hola mundo" a un entorno público: https://rinde.meratim.workers.dev

## Fase 1: autenticación (ADR-0007)
* [x] Backend: registro, inicio y cierre de sesión, recuperación con código; argon2id; sesiones opacas en cookie `__Host-`; CSRF por encabezado propio
* [x] Límite de intentos fallidos por cuenta (NIST SP 800-63B-4)
* [x] Límite por dirección de origen y por registros; limpieza de intentos viejos en cada escritura
* [x] Frontend: pantallas de registro, inicio de sesión, recuperación y guardado del código
* [x] Test de autorización reutilizable (recurso ajeno → 404), construido con las cuentas (ADR-0009)

## Fase 2: cuentas y transacciones
* [x] Kernel de dinero: `Money` y `Currency`
* [x] Cuentas (efectivo, banco, tarjeta, billetera cripto) con moneda propia: API y pantallas (lista, alta, detalle con renombrar y archivar)
* [x] Ingresos y gastos con categorías propias y sembradas, y saldo por cuenta
* [x] Transferencias entre cuentas propias (no cuentan como gasto), con el monto de
  cada lado cuando cambian de moneda, y en la misma lista que los movimientos
  (ADR-0014)
* [x] Paginación por cursor, `Idempotency-Key` y log de auditoría append-only
* [x] Filtros por categoría y por texto en la lista de movimientos, sincronizados
  con la dirección. La búsqueda pliega tildes y mayúsculas en una columna propia
* [x] Tipo de cuenta billetera virtual (Mercado Pago, Ualá, Naranja X), con pesos
  y dólares. Bitcoin sigue solo en billeteras cripto (ADR-0009, decisión 4)

## Fase 3: cotizaciones (ADR-0002)
* [x] Puerto `RateProvider` + adaptadores + fallback + caché + histórico propio
  (ADR-0016). El precio del Bitcoin (par BTC/USD) llegó después, con Kraken y
  Bitstamp y conversión en dos pasos (ADR-0029)
* [x] Conversión al consultar, con el histórico guardado, y moneda y tipo de
  referencia por usuario (ADR-0017, reemplaza el snapshot por transacción)
* [x] Gastos en dólares con tarjeta: se valúan con el dólar de referencia y el pago
  del resumen guarda lo que se pagó. Cierra la pregunta abierta de ADR-0002
  (ADR-0030)

## Fase 4: dashboard
* [x] Gasto por categoría, flujo mensual, patrimonio neto en ARS y en USD (tipo elegido).
  Endpoint en ADR-0018 y pantalla en el inicio en ADR-0020
* [x] Filtros globales sincronizados con la URL; alternativa en tabla para accesibilidad
  (ADR-0020)
* [x] Objetivo medible: p95 < 300 ms del endpoint de dashboard con 50k transacciones
  (sembradas). Lo verifica una prueba en CI; medición local: p95 de 123 ms (ADR-0018)

## Fase 5: presupuestos y alertas
* [x] Presupuestos mensuales por categoría, con vigencia desde el mes en curso y en
  su propia moneda (ADR-0021)
* [x] Alertas in-app al 80 % y 100 %, disparadas por eventos de dominio al registrar gastos
  (ADR-0022)

## Fase 6: importación
* [x] CSV genérico con columnas a elegir: vista previa y deduplicación por huella (ADR-0023)
* [x] Reglas de categorización que se guardan desde la vista previa (ADR-0024)
* [x] Resumen PDF de Banco Macro, verificado con el saldo de cada línea y sus totales de
  control (ADR-0023)

## Fase 7: diferenciales Argentina
* [x] Reportes en pesos constantes (ajuste por IPC, ADR-0025)
* [x] Gastos en cuotas (reparto exacto por resto mayor, ADR-0026)
* [x] Transacciones recurrentes (se generan solas al llegar su fecha, ADR-0027)

## Fase 8: portfolio
* [x] Cuenta demo con datos sembrados realistas (sin registro): una por visita, que se borra sola (ADR-0028)
* [x] README: arquitectura, diagrama, ADRs, capturas, cómo correrlo, métricas reales
* [x] Playwright e2e de los 3 flujos críticos contra el entorno completo. El
  andamiaje ya existe y corre en CI desde la fase 0: se adelantó porque es el
  único tipo de prueba que ve el maquetado (ADR-0013)

## Seguridad, después de las fases
* [x] Lectura del PDF en un proceso aislado con tope de memoria, CPU y tiempo, contra
  bombas de descompresión (ADR-0031)
* [x] Secreto compartido entre el Worker y la API: nadie llama directo a Render ni
  esquiva los límites por dirección (ADR-0032)
* [x] Análisis estático de seguridad con CodeQL en Python, TypeScript y workflows
* [x] Puntaje de la cadena de suministro con OpenSSF Scorecard, publicado con insignia
* [x] Insignia passing de OpenSSF Best Practices
* [x] Respaldo diario de la base fuera de Neon, probado y cifrado, con la guía para
  restaurarlo (ADR-0033)
* [x] Borrar la cuenta con todos sus datos, confirmado con la contraseña (ADR-0034)
* [x] Exportar todos los datos propios en un JSON (ADR-0034)
* [x] Registro de eventos de seguridad con el vocabulario de OWASP (ADR-0035)
* [x] Alertas sobre el registro de seguridad: un workflow lo lee cada hora y avisa en
  un issue, solo con conteos, si algo pasa su umbral (ADR-0040)
* [x] Política de seguridad (SECURITY.md) con reporte privado en GitHub, y modelo de
  amenazas STRIDE con los riesgos aceptados y lo que los cerraría
* [x] Un rol de la base para las migraciones y otro, que solo lee y escribe filas, para
  la API; la CI corre todos los tests de integración con ese rol (ADR-0037)
* [x] Verificación en dos pasos opcional con una app de autenticación (TOTP), con el
  secreto cifrado con AES-GCM y cada código de un solo uso (ADR-0038)
* [x] Tope diario de códigos equivocados del segundo factor: 20 en 24 horas por cuenta,
  con una alerta desde el primer pedido frenado (ADR-0050)
* [x] App instalable (PWA): manifest, ícono y un service worker que guarda solo el
  código, nunca datos; sin red abre y avisa que no hay conexión (ADR-0039)
* [x] Lista de componentes (SBOM) y firma de la imagen con Sigstore, con procedencia
  SLSA; el CD verifica las firmas antes de migrar y desplegar (ADR-0043)
* [x] Fuzzing continuo de los lectores de la importación con Atheris, guiado por la
  cobertura y a partir de semillas válidas (ADR-0049)

## Después (solo si hay tiempo)
* Ingreso con Google y Microsoft por OpenID Connect (código con PKCE, validado en el
  backend), con la misma sesión en cookie. Requiere un ADR que reemplace a ADR-0007
  (hoy sin email ni datos personales), dominio propio para las URL de retorno y
  vinculación solo desde una sesión abierta, nunca por coincidencia de email
* [x] Que el PR de Dependabot que sube `@playwright/test` actualice también la imagen
  de Playwright de la CI: la imagen vive en un Dockerfile y un grupo de Dependabot
  sube las dos en el mismo PR (ADR-0041)
* Llaves de acceso (WebAuthn) como otro segundo factor, resistente al phishing, cuando
  haya dominio propio: cada llave queda atada al dominio (ADR-0038)
* [x] Trazas con OpenTelemetry de la API, la base y las fuentes externas, exportadas por
  OTLP con una lista blanca de atributos: no sale ningún dato personal (ADR-0042)
* [x] Alertas operativas por email desde Grafana Cloud: errores 5xx y lentitud sobre las
  métricas de las trazas, y un chequeo externo de disponibilidad (ADR-0044)
* [x] Accesibilidad de páginas enteras: axe-core con WCAG 2.2 A y AA en cada pantalla,
  con el contraste real de los dos temas, en Playwright
* [x] Presupuesto de rendimiento con Lighthouse CI sobre el ingreso, y letras de reserva
  ajustadas para que la pantalla no salte al llegar las tipografías (ADR-0046)
* Notificaciones por email
