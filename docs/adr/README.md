# Architecture Decision Records

| N.º | Título | Estado | Fecha |
|-----|--------|--------|-------|
| [0001](0001-monolito-modular-fastapi-clean-architecture.md) | Monolito modular con FastAPI y Clean Architecture | Aceptado | 2026-09-11 |
| [0002](0002-representacion-de-dinero-y-cotizaciones.md) | Representación de dinero y cotizaciones múltiples | Aceptado, en parte reemplazado por ADR-0017; pregunta del dólar tarjeta cerrada por ADR-0030 | 2026-09-11 |
| [0003](0003-gestion-de-estado-frontend.md) | Gestión de estado en el frontend | Aceptado, en parte reemplazado por ADR-0020 | 2026-09-11 |
| [0004](0004-estrategia-de-ramas.md) | Estrategia de ramas | Aceptado | 2026-09-11 |
| [0005](0005-hosting-gratuito.md) | Hosting gratuito con Cloudflare, Render y Neon | Aceptado | 2026-09-11 |
| [0006](0006-sistema-de-diseno.md) | Sistema de diseño propio sobre Material 3 | Aceptado | 2026-09-11 |
| [0007](0007-autenticacion.md) | Autenticación con usuario, contraseña y código de recuperación | Aceptado | 2026-09-11 |
| [0008](0008-nombre-del-proyecto.md) | Nombre del proyecto y elemento firma | Aceptado | 2026-09-16 |
| [0009](0009-modelo-de-cuentas.md) | Modelo de cuentas | Aceptado | 2026-09-17 |
| [0010](0010-excepciones-de-la-csp.md) | Excepciones puntuales de la CSP | Aceptado | 2026-09-17 |
| [0011](0011-modelo-de-movimientos.md) | Modelo de movimientos | Aceptado | 2026-09-18 |
| [0012](0012-chequeos-locales-y-en-ci.md) | Chequeos locales y su relación con la CI | Aceptado | 2026-09-18 |
| [0013](0013-pruebas-de-extremo-a-extremo.md) | Pruebas de extremo a extremo | Aceptado | 2026-09-18 |
| [0014](0014-modelo-de-transferencias.md) | Modelo de transferencias | Aceptado | 2026-09-19 |
| [0015](0015-auto-merge-de-dependabot.md) | Integración automática de parches de Dependabot con una GitHub App | Aceptado | 2026-11-09 |
| [0016](0016-fuentes-de-cotizaciones.md) | Fuentes de cotizaciones y cómo se llena el histórico | Aceptado | 2026-11-10 |
| [0017](0017-conversion-al-consultar.md) | Conversión al consultar y preferencias de referencia | Acepta y reemplaza en parte a ADR-0002 | 2026-11-10 |
| [0018](0018-modelo-de-lectura-del-dashboard.md) | Modelo de lectura del dashboard e histórico de cotizaciones por serie | Aceptado | 2026-11-11 |
| [0019](0019-navegador-de-ci-en-contenedor.md) | El job de frontend corre en la imagen oficial de Playwright | Aceptado | 2026-11-11 |
| [0020](0020-pantalla-del-dashboard.md) | Pantalla del dashboard: gráficos, tabla equivalente y filtros en la URL | Acepta y reemplaza en parte a ADR-0003 | 2026-11-11 |
| [0021](0021-modelo-de-presupuestos.md) | Modelo de presupuestos: topes mensuales con vigencia, en su propia moneda | Aceptado | 2026-11-12 |
| [0022](0022-alertas-de-presupuesto.md) | Alertas de presupuesto: eventos en el proceso, evaluación por estado | Aceptado | 2026-11-12 |
| [0023](0023-modelo-de-importacion.md) | Importación de movimientos: lote guardado, vista previa y huella por línea | Aceptado | 2026-11-12 |
| [0024](0024-reglas-de-categoria.md) | Reglas de categoría al importar: texto contenido, gana la más específica | Aceptado | 2026-11-12 |
| [0025](0025-pesos-constantes.md) | Pesos constantes con el IPC del INDEC: índice oficial, solo el flujo mensual | Aceptado | 2026-11-14 |
| [0026](0026-compras-en-cuotas.md) | Compras en cuotas: plan con reparto exacto, cada cuota se genera al llegar su fecha | Aceptado | 2026-11-14 |
| [0027](0027-movimientos-recurrentes.md) | Movimientos recurrentes: una regla que genera cada vez al llegar su fecha | Aceptado | 2026-11-14 |
| [0028](0028-cuenta-demo.md) | Cuenta demo: una por visita, sembrada al crearse, que se borra sola | Aceptado | 2026-11-15 |
| [0029](0029-precio-del-bitcoin.md) | Precio del Bitcoin: Kraken con Bitstamp de respaldo, y conversión en dos pasos | Aceptado | 2026-11-16 |
| [0030](0030-gastos-en-dolares-con-tarjeta.md) | Gastos en dólares con tarjeta: se valúan con el dólar de referencia, y el pago guarda lo que se pagó | Aceptado | 2026-11-17 |
| [0031](0031-pdf-en-proceso-aislado.md) | La lectura de un PDF corre en un proceso aislado con topes | Aceptado | 2026-11-18 |
| [0032](0032-secreto-entre-worker-y-api.md) | Solo el Worker habla con la API: un secreto compartido de origen | Aceptado, con un supuesto corregido por ADR-0051 | 2026-11-18 |
| [0033](0033-respaldos-de-la-base.md) | Respaldo diario de la base, cifrado y probado, en GitHub Actions | Aceptado | 2026-11-21 |
| [0034](0034-borrar-la-cuenta-y-exportar-los-datos.md) | Borrar la cuenta en el momento y exportar los datos en un JSON | Aceptado | 2026-11-21 |
| [0035](0035-registro-de-eventos-de-seguridad.md) | Registro de eventos de seguridad en JSON, con el vocabulario de OWASP | Aceptado | 2026-11-22 |
| [0036](0036-mantener-despierta-la-api.md) | Mantener despierta la API con un Cron Trigger del Worker | Aceptado | 2026-11-23 |
| [0037](0037-rol-de-la-base-para-la-api.md) | Un rol de la base para las migraciones y otro, que solo lee y escribe filas, para la API | Aceptado | 2026-12-15 |
| [0038](0038-verificacion-en-dos-pasos.md) | Verificación en dos pasos con TOTP y el secreto cifrado con AES-GCM | Aceptado | 2026-12-16 |
| [0039](0039-aplicacion-instalable.md) | Aplicación instalable con un service worker propio que guarda solo el código | Aceptado | 2026-12-18 |
| [0040](0040-alertas-de-seguridad.md) | Alertas de seguridad con un workflow que lee el registro de Render y avisa en un issue | Aceptado | 2026-12-18 |
| [0041](0041-imagen-de-playwright-con-dependabot.md) | La imagen de Playwright de la CI se actualiza con Dependabot, en el mismo PR que la biblioteca | Aceptado | 2026-12-18 |
| [0042](0042-trazas-con-opentelemetry.md) | Trazas con OpenTelemetry, exportadas por OTLP con una lista blanca de atributos | Aceptado | 2026-12-19 |
| [0043](0043-sbom-y-firma-de-la-imagen.md) | SBOM y firma de la imagen de la API con atestaciones de GitHub | Aceptado | 2026-12-19 |
| [0044](0044-alertas-operativas.md) | Alertas operativas en Grafana Cloud, sobre métricas de las trazas y un chequeo externo | Aceptado | 2026-12-20 |
| [0045](0045-licencia-mit.md) | Licencia MIT | Aceptado | 2026-12-21 |
| [0046](0046-presupuesto-de-rendimiento.md) | Presupuesto de rendimiento con Lighthouse CI y letras de reserva ajustadas | Aceptado | 2026-12-21 |
| [0047](0047-tope-de-montos-guardados.md) | Tope de los montos que se guardan y pruebas de propiedades en la importación | Aceptado | 2026-12-21 |
| [0048](0048-versiones-con-release-please.md) | Versiones numeradas con release-please y una GitHub App propia | Aceptado | 2026-12-22 |
| [0049](0049-fuzzing-con-atheris.md) | Fuzzing de la importación con Atheris, en Python 3.14 | Aceptado | 2026-12-23 |
| [0050](0050-tope-diario-del-segundo-factor.md) | Tope diario de códigos equivocados del segundo factor | Aceptado | 2026-12-29 |
| [0051](0051-direccion-del-visitante-desde-el-worker.md) | El Worker le informa a la API la dirección del visitante | Aceptado | 2026-12-30 |
