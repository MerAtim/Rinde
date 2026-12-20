# Alertas operativas

Tres alarmas en Grafana Cloud avisan por email cuando la API anda mal: si da errores, si se pone lenta o si deja de responder. Las dos primeras se calculan a partir de las trazas ([docs/trazas.md](trazas.md)); la tercera es un chequeo externo que entra a la app cada 5 minutos. El porqué de cada umbral está en [ADR-0044](adr/0044-alertas-operativas.md).

Son distintas de las [alertas de seguridad](alertas-de-seguridad.md), que leen el registro de seguridad y avisan en un issue.

| Alarma | Se dispara si | Desde |
| --- | --- | --- |
| Errores de la API | Más de 2 respuestas 5xx en 15 minutos | Métricas de las trazas |
| API lenta | El 95 % de los pedidos tarda más de 1 segundo en 15 minutos, con al menos 10 pedidos | Métricas de las trazas |
| API caída | El chequeo externo falla 2 de sus 3 ejecuciones de 15 minutos | Chequeo sintético |

## Puesta en marcha (una sola vez)

Requiere tener las trazas andando ([docs/trazas.md](trazas.md)).

### 1. Generar métricas a partir de las trazas

Sobre trazas sueltas no se puede alertar: hacen falta números. En Grafana, **Observability**, **Configuration**, pestaña **Traces metrics generation**: activarla. Viene apagada y no genera datos para atrás.

Las opciones de esa pestaña quedan como vienen. "Span name sanitization" agrupa nombres con identificadores; Rinde ya manda la ruta como plantilla, así que no cambia nada y queda de red de seguridad.

Para comprobarlo, después de usar la app un minuto, en **Explore** con la fuente que termina en `-prom`:

```promql
traces_spanmetrics_calls_total{service="rinde-api"}
```

Tiene que mostrar una serie por ruta. Los tiempos están en `traces_spanmetrics_latency`, un histograma nativo: no hay métrica `_bucket`.

### 2. Adónde llegan los avisos

**Alerts & IRM**, **Alerting**, **Contact points**, **Add contact point**:

* nombre: `rinde-email`;
* integración: Email, con la dirección de quien opera Rinde.

Grafana Cloud manda los emails por su cuenta: no hace falta un servidor de correo ni un dominio propio. Con ese servidor, solo acepta direcciones de miembros de la organización; si no, la prueba falla con "not members of this organization". Hay que usar el email de una cuenta de Grafana, o invitar la dirección como usuario con el rol más bajo ("No basic role" o Viewer): solo existe para recibir los avisos.

Antes de guardar, **Test** con el mensaje **Predefined**: tiene que llegar un email.

### 3. Las dos alarmas sobre las trazas

**Alerts & IRM**, **Alerting**, **Alert rules**, **New alert rule**. Para cada una:

* fuente: la que termina en `-prom`, en modo **Code**;
* carpeta `Rinde`, grupo de evaluación `rinde-api` cada 1 minuto;
* en **Configure no data and error handling**: sin datos, **Normal**; con error, **Error**. Sin pedidos no hay series, y eso no es una falla;
* contacto: `rinde-email`.

**Errores de la API.** Umbral: **IS ABOVE 2**. Período pendiente: ninguno (0s).

```promql
sum(increase(traces_spanmetrics_calls_total{service="rinde-api", span_kind="SPAN_KIND_SERVER", status_code="STATUS_CODE_ERROR"}[15m]))
```

Solo cuenta los pedidos que recibe la API (`SPAN_KIND_SERVER`), no sus consultas a la base. Un pedido queda como error solo con una respuesta 5xx: un 401 o un 404 son respuestas correctas a un pedido equivocado.

**API lenta.** Umbral: **IS ABOVE 1**. Período pendiente: 5 minutos.

```promql
histogram_quantile(0.95, sum(rate(traces_spanmetrics_latency{service="rinde-api", span_kind="SPAN_KIND_SERVER"}[15m])))
  and on ()
sum(increase(traces_spanmetrics_calls_total{service="rinde-api", span_kind="SPAN_KIND_SERVER"}[15m])) >= 10
```

La primera parte es el tiempo en segundos por debajo del cual queda el 95 % de los pedidos. La segunda hace que, con menos de 10 pedidos en la ventana, la consulta no devuelva nada: con dos visitas, una sola lenta no es una tendencia. Como es un histograma nativo, `histogram_quantile` va sin `by (le)`.

### 4. El chequeo externo

**Testing and Synthetics**, **Synthetics**, **Checks**, **Add new check**, tipo **API Endpoint**, HTTP:

* nombre: `rinde-api-live`;
* URL: `https://rinde.meratim.workers.dev/api/health/live`, método GET;
* frecuencia: cada 5 minutos;
* sonda: una sola, la más cercana (São Paulo);
* respuesta válida: código 200;
* alertas: **Failed Checks**, "al menos 2 de 3 ejecuciones fallan en los últimos 15 minutos". Grafana no acepta 2 en 10 minutos: no cuenta la ventana justa y calcula una sola ejecución;
* destino: estas alertas no usan el contact point de cada regla sino las políticas de notificación. En **Email addresses** va la misma dirección de `rinde-email` (miembro de la organización): Grafana crea el contacto y la política para los chequeos;
* TLS Certificate y Latency quedan apagadas: Cloudflare renueva el certificado de `workers.dev` y la lentitud ya la vigila la otra alarma.

Va contra `/api/health/live` y no contra `/api/health/ready` a propósito: `ready` consulta la base y la despierta. Cada 5 minutos, Neon no se dormiría nunca y pasaría las 100 CU-horas del plan gratuito ([ADR-0005](adr/0005-hosting-gratuito.md)). Es el mismo motivo por el que el Worker usa `live` para mantener despierta la API ([ADR-0036](adr/0036-mantener-despierta-la-api.md)). Pasa por el Worker, así que prueba toda la cadena: Cloudflare, el secreto de origen y Render.

Son unas 8.640 ejecuciones por mes, dentro de las 100.000 del plan gratuito.

### 5. Probarlas

* **Contacto:** en el contact point, **Test**. Tiene que llegar un email.
* **Alarmas de trazas:** en cada regla, la vista previa tiene que mostrar un valor (o "No data" si no hubo pedidos en 15 minutos). Bajar un umbral a 0 por un momento, usar la app y ver que pasa a "Firing" y llega el email; después volverlo a su valor.
* **Chequeo externo:** en su página tiene que figurar "Up" y un tiempo de respuesta.

## Si llega un aviso

* **Errores de la API.** En **Explore**, fuente de trazas, buscar con TraceQL `{ resource.service.name = "rinde-api" && status = error }`. La traza dice la ruta, el tipo de excepción (`exception.type`) y qué tramo falló: la base, una fuente externa o el código. El mensaje de la excepción no viaja ([ADR-0042](adr/0042-trazas-con-opentelemetry.md)); está en los logs de Render.
* **API lenta.** En la traza más lenta, el tramo más largo dice dónde se fue el tiempo. Si fue justo después de un despliegue o un reinicio, son los primeros pedidos en frío y se resuelve solo.
* **API caída.** Mirar en este orden: el estado de Render, el de Cloudflare y la última corrida del CD. Si Render pide un desafío, el Worker responde `503 API_UNAVAILABLE` ([ADR-0036](adr/0036-mantener-despierta-la-api.md)).

## Qué no cubre

* Si la base se cae y nadie usa la app, nada avisa hasta el primer pedido, que dispara la alarma de errores. El respaldo diario también falla y abre un issue ([docs/respaldos.md](respaldos.md)).
* Las reglas viven en Grafana, no en el repositorio: esta guía es su definición. Si se cambian allá, hay que cambiarlas acá.
