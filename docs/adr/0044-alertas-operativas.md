# ADR-0044: Alertas operativas en Grafana Cloud, sobre métricas de las trazas y un chequeo externo

* **Estado:** Aceptado
* **Fecha:** 2026-12-20

## Contexto

Desde [ADR-0042](0042-trazas-con-opentelemetry.md), cada pedido a la API deja una traza en Grafana Cloud. Pero nadie las mira: si la API empieza a dar errores, se pone lenta o se cae, nadie se entera hasta que lo nota quien la usa. Las [alertas de seguridad](0040-alertas-de-seguridad.md) cubren ataques, no fallas.

Restricciones:

* Sin presupuesto ni dominio propio: los avisos no pueden depender de un servidor de correo propio.
* Una sola persona opera Rinde, y el tráfico es bajo: pocos pedidos por hora, y horas sin ninguno.
* Neon Free da 100 CU-horas por mes y suspende la base tras 5 minutos sin uso ([ADR-0005](0005-hosting-gratuito.md)).
* El repositorio es público.

Hechos verificados el 2026-12-20, en el stack de Rinde:

* Grafana Cloud genera métricas a partir de las trazas si se activa "Traces metrics generation" (viene apagada y no genera datos para atrás). Salen `traces_spanmetrics_calls_total` y `traces_spanmetrics_latency`, este último como histograma nativo, con las etiquetas `service`, `span_kind`, `span_name` y `status_code`. Los nombres son las rutas como plantilla (`PUT /api/budgets/{category_id}`).
* Según las convenciones de OpenTelemetry, un tramo de servidor queda con `status_code="STATUS_CODE_ERROR"` solo con una respuesta 5xx; los 4xx quedan sin error.
* Grafana Cloud manda los emails de alerta por su cuenta, sin configurar SMTP.
* El plan gratuito incluye 100.000 ejecuciones de chequeos sintéticos por mes.

## Opciones consideradas

### Dónde alertar

| | A. Grafana Alerting sobre las métricas de las trazas | B. Un workflow de GitHub que consulta la API | C. Un servicio de monitoreo aparte (UptimeRobot, Better Stack) |
| --- | --- | --- | --- |
| Ve errores y tiempos | Sí, por ruta | Solo si responde | Solo si responde |
| Credenciales nuevas | Ninguna: corre donde ya están las trazas | Ninguna | Una cuenta más |
| Demora | Minutos | GitHub demora las corridas programadas, a veces horas (ya pasó con ADR-0040) | Minutos |
| Avisos | Email de Grafana | Issue | Email del servicio |

### Cómo saber si la API está viva

| | D. Chequeo sintético a `/api/health/live` | E. Chequeo sintético a `/api/health/ready` | F. Alarma por falta de trazas |
| --- | --- | --- | --- |
| Qué prueba | Cloudflare, el Worker, el secreto de origen y Render | Lo mismo, más la base | Nada útil: sin visitas no hay trazas |
| Costo en Neon | Ninguno | Despierta la base cada 5 minutos: no se duerme nunca y pasa las 100 CU-horas | Ninguno |
| Falsas alarmas | Pocas | Pocas | Cada noche sin visitas |

### Cómo versionar las reglas

| | G. Definición en una guía del repositorio, reglas creadas a mano | H. Terraform o la API de provisión desde la CI |
| --- | --- | --- |
| Secretos nuevos | Ninguno | Un token de Grafana con permiso de escribir alertas, en GitHub |
| Desvío entre lo escrito y lo real | Posible, si alguien cambia una regla en Grafana | Imposible |
| Costo para 3 reglas | Bajo | Un proveedor, un estado y un secreto más |

## Decisión

**A, D y G.** Tres alarmas en Grafana Cloud que avisan por email:

* **Errores:** más de 2 respuestas 5xx en 15 minutos. Se cuenta por cantidad y no por porcentaje porque con poco tráfico un porcentaje salta de 0 a 50 % con un solo pedido. Uno solo puede ser un corte de red con Neon; tres en 15 minutos ya no.
* **Lentitud:** el percentil 95 por encima de 1 segundo en 15 minutos, solo si hubo al menos 10 pedidos, y sostenido 5 minutos. En la CI, el dashboard con 50.000 movimientos responde en 123 ms de p95 con un límite de 300 ms; en producción la instancia tiene 0,1 CPU, y 1 segundo deja margen para eso sin tapar un problema real.
* **Caída:** un chequeo sintético a `/api/health/live` cada 5 minutos desde una sonda en São Paulo; avisa si fallan 2 de sus 3 ejecuciones en 15 minutos. Una sola falla puede ser de la red de la sonda. La ventana es de 15 y no de 10 minutos porque Grafana, en 10, cuenta una sola ejecución y no admite el umbral de 2.

Las dos primeras tratan la falta de datos como normal: sin pedidos no hay series. La definición exacta de cada regla está en [docs/alertas-operativas.md](../alertas-operativas.md).

Se elige A sobre B porque ve lo que pasa por dentro (qué ruta falla, cuánto tarda) y no depende de la puntualidad de las corridas programadas de GitHub. D sobre E por el costo en Neon. G sobre H porque, para tres reglas, sumar un token con permiso de escritura en GitHub agrega más riesgo que el desvío que evita.

## Consecuencias

**Positivas:**

* Una falla, una lentitud o una caída llegan por email en minutos, sin que nadie tenga que mirar.
* El aviso de errores lleva a la traza, que dice qué tramo falló.
* Sin secretos nuevos, sin costo y sin dominio propio.

**Negativas y riesgos aceptados:**

* **Una caída de la base sin visitas no avisa** hasta el primer pedido, que dispara la alarma de errores. El respaldo diario también falla y abre un issue ([ADR-0033](0033-respaldos-de-la-base.md)). Se acepta para no gastar las horas de Neon.
* **El primer error de una ruta nueva puede no contarse:** `increase` necesita dos muestras, y la serie de errores de esa ruta nace con el primero. Con el umbral en más de 2, en el peor caso se avisa con el cuarto error.
* **Las reglas pueden desviarse de la guía** si se cambian en Grafana. La guía dice que se cambian las dos juntas.
* **Después de un despliegue**, los primeros pedidos en frío pueden disparar la alarma de lentitud. Los 5 minutos de espera y el mínimo de 10 pedidos lo atenúan.
* **Se suma uso de métricas** en Grafana Cloud: unas series por ruta, lejos de las 10.000 del plan gratuito.

## Referencias

* [Metrics-generator en Grafana Cloud Traces](https://grafana.com/docs/grafana-cloud/send-data/traces/configure/metrics-generator/)
* [Alertas sobre trazas](https://grafana.com/docs/grafana-cloud/observe-and-act/alert-and-measure-reliability/alerting/examples/trace-based-alerts/)
* [Synthetic Monitoring](https://grafana.com/products/cloud/synthetic-monitoring/)
* [OpenTelemetry: estado de los tramos HTTP](https://opentelemetry.io/docs/specs/semconv/http/http-spans/#status)
* Google SRE, [Monitoring Distributed Systems](https://sre.google/sre-book/monitoring-distributed-systems/): alertar sobre síntomas (errores, latencia, disponibilidad) y no sobre causas
