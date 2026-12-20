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

Probado el 2026-12-19. La cuenta nueva arranca con 14 días de prueba y después pasa sola al plan gratuito.

1. Crear una cuenta en Grafana Cloud y un stack, en la región más cercana a Render.
2. Sacar el destino y el número de instancia: en el stack, **Connections**, **Add new connection**, **OpenTelemetry (OTLP)**. El último paso muestra `OTEL_EXPORTER_OTLP_ENDPOINT` (del estilo `https://otlp-gateway-prod-<región>.grafana.net/otlp`) y, dentro de `OTEL_EXPORTER_OTLP_HEADERS`, el número de instancia: `base64(<instancia>:<token>)`. **No usar el botón "Create token" de esa pantalla:** arma un token que además escribe métricas, logs y perfiles y lee el stack, y ahí no se puede achicar.
3. Crear el token con lo mínimo: **Administration**, **Users and access**, **Cloud access policies**, **Create access policy**. Nombre `rinde-api-trazas` y, en *Scopes*, solo **traces: Write**. Sin rangos de IP: las de salida de Render pueden cambiar sin aviso, y las trazas dejarían de llegar sin que nadie lo note.
4. En la política, **Add token**, sin vencimiento. El token se muestra una sola vez: va directo al gestor de contraseñas.
5. Armar el valor de la cabecera en la máquina propia, para que el token no pase por ningún otro lado. En PowerShell, reemplazando `<instancia>`:

   ```powershell
   $t = Read-Host "Token"; [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes("<instancia>:$t")) | Set-Clipboard
   ```

   El resultado queda en el portapapeles.
6. Cargar en Render, en el servicio de la API, en **Environment**:
   * `OTEL_EXPORTER_OTLP_ENDPOINT`: la URL del paso 2. Va sin credenciales y con `https`: si no, la API no arranca.
   * `OTEL_EXPORTER_OTLP_HEADERS`: `Authorization=Basic%20` seguido, sin espacio, de lo que quedó en el portapapeles. El `%20` es el espacio codificado, como pide la variable. Es un secreto: nunca se pega en un issue ni en un chat.

   Las otras variables que muestra Grafana no hacen falta: Rinde ya manda `service.name` y usa `http/protobuf` por omisión.
7. Guardar. Render redespliega la API.
8. Hacer un par de pedidos y buscar en Grafana, en **Drilldown**, **Traces**, con `service.name = rinde-api`. Cada traza lleva la versión desplegada en `service.version`. Un pedido sin sesión corta con 401 antes de tocar la base, así que para ver las consultas hay que entrar con un usuario.

Si no llega nada en unos minutos, buscar `Failed to export` en los logs de la API en Render. Un 401 quiere decir que la cabecera está mal: falta `Authorization=Basic%20` al principio o el Base64 no lleva `<instancia>:` adelante del token.

Con las trazas andando, las alarmas por errores, lentitud y caída se configuran según [docs/alertas-operativas.md](alertas-operativas.md).

## Si se llega a la cuota

El plan gratuito cubre 50 GB de trazas por mes. Si se llega, se puede guardar una parte de las trazas sin tocar código, con estas dos variables en Render:

* `OTEL_TRACES_SAMPLER=traceidratio`
* `OTEL_TRACES_SAMPLER_ARG=0.25` (una de cada cuatro)

## Rotar o revocar el token

1. En la política `rinde-api-trazas`, **Add token**.
2. Armar la cabecera como en el paso 5, reemplazar `OTEL_EXPORTER_OTLP_HEADERS` en Render y esperar el redespliegue.
3. Borrar el token viejo en la política.

Para apagar las trazas, borrar `OTEL_EXPORTER_OTLP_ENDPOINT` en Render.

## En local

Con un Jaeger en la máquina (la imagen oficial `jaegertracing/jaeger` expone OTLP en el puerto 4318 y la interfaz en el 16686), alcanza con levantar la API con `OTEL_EXPORTER_OTLP_ENDPOINT=http://localhost:4318`. Fuera de producción se acepta `http`.
