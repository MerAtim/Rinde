# Trazas

La API manda trazas por OpenTelemetry a un servicio externo ([ADR-0042](adr/0042-trazas-con-opentelemetry.md)). Una traza es el recorrido de un pedido: cuánto tardó la API y, adentro, cada consulta a la base y cada llamada a una fuente externa.

Sin `OTEL_EXPORTER_OTLP_ENDPOINT` las trazas están apagadas. Así corren la CI, el entorno local y los tests.

## Qué sale y qué no

Sale solo lo que está en la lista blanca de `backend/src/rinde/shared/infrastructure/telemetry.py`:

* El método y la ruta como plantilla (`GET /api/accounts/{account_id}`), el código de respuesta y el tipo de error.
* El host y el puerto del servidor: el de la fuente externa o el de la base.
* El texto SQL, con los parámetros sin reemplazar.
* El tipo de una excepción.

Nunca salen la consulta de la URL, la IP ni el navegador de quien llama, la URL completa de una llamada externa, el mensaje ni la traza de una excepción, ni los valores de una consulta. Tampoco se aceptan ni se mandan cabeceras `traceparent`. Los chequeos de salud no dejan traza.

Para sumar un atributo a la lista hay que justificarlo en el PR: qué pregunta responde y por qué no puede traer datos de una persona.

## Puesta en marcha en Grafana Cloud

1. Crear una cuenta en Grafana Cloud con el plan gratuito y un stack. Elegir la región más cercana a la de Render.
2. En el portal del stack, abrir la conexión **OpenTelemetry** (OTLP) y generar un token. Si deja elegir permisos, dejar solo escribir trazas (`traces:write`): el token no necesita leer nada.
3. La pantalla muestra dos valores. Cargarlos en Render, en el servicio de la API, en **Environment**:
   * `OTEL_EXPORTER_OTLP_ENDPOINT`: la URL del gateway, del estilo `https://otlp-gateway-prod-<región>.grafana.net/otlp`. Va sin credenciales y con `https`: si no, la API no arranca.
   * `OTEL_EXPORTER_OTLP_HEADERS`: `Authorization=Basic%20<token en Base64>`, tal como lo da Grafana. Es un secreto: se guarda también en el gestor de contraseñas y nunca se pega en un issue ni en un chat.
4. Guardar. Render redespliega la API.
5. Hacer un par de pedidos desde la app y buscar en Grafana, en **Explore** con la fuente de trazas (Tempo), `service.name = rinde-api`. Cada traza lleva la versión desplegada en `service.version`.

## Si se llega a la cuota

El plan gratuito cubre 50 GB de trazas por mes. Si se llega, se puede guardar una parte de las trazas sin tocar código, con estas dos variables en Render:

* `OTEL_TRACES_SAMPLER=traceidratio`
* `OTEL_TRACES_SAMPLER_ARG=0.25` (una de cada cuatro)

## Rotar o revocar el token

1. Generar un token nuevo en Grafana Cloud.
2. Reemplazar `OTEL_EXPORTER_OTLP_HEADERS` en Render y esperar el redespliegue.
3. Revocar el token viejo en Grafana Cloud.

Para apagar las trazas, borrar `OTEL_EXPORTER_OTLP_ENDPOINT` en Render.

## En local

Con un Jaeger en la máquina (la imagen oficial `jaegertracing/jaeger` expone OTLP en el puerto 4318 y la interfaz en el 16686), alcanza con levantar la API con `OTEL_EXPORTER_OTLP_ENDPOINT=http://localhost:4318`. Fuera de producción se acepta `http`.
