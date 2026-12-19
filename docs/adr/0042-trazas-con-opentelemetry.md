# ADR-0042: Trazas con OpenTelemetry, exportadas por OTLP con una lista blanca de atributos

* **Estado:** Aceptado
* **Fecha:** 2026-12-19

## Contexto

Hoy se sabe si la API respondió y con qué código, pero no por qué un pedido tardó: si fue la base, una fuente de cotizaciones o el propio código. Los números de rendimiento se miden en la CI ([README](../../README.md), "Calidad, medida"), no en producción. Lo que falta es observabilidad: poder ver, en producción, el recorrido de un pedido.

OpenTelemetry es el estándar abierto de la CNCF para eso, con instrumentación oficial para FastAPI, SQLAlchemy y httpx, y un protocolo (OTLP) que aceptan casi todos los servicios de observabilidad.

Restricciones:

* Sin presupuesto: el destino tiene que tener un plan gratuito.
* Las trazas salen de Render hacia un tercero. Rinde guarda datos financieros y personales (Ley 25.326): nada de eso puede viajar en una traza.
* La API corre en una instancia de 0,1 CPU y 512 MB ([ADR-0005](0005-hosting-gratuito.md)).
* El repositorio es público.

Hechos verificados el 2026-12-19:

* Con la instrumentación oficial (0.67b2) y sin configurar nada, una prueba mostró que los tramos llevan la consulta de la URL (`url.query`), la IP de quien llama (`client.address`), el navegador (`user_agent.original`), la URL completa de las llamadas externas (`url.full`; la de Pwned Passwords lleva los primeros cinco caracteres del hash de la contraseña) y el mensaje y la traza de cada excepción. Un error de unicidad de PostgreSQL cita el valor que chocó.
* El texto SQL sale con los parámetros sin reemplazar (`%(secret)s`). Todas las consultas de Rinde usan parámetros ligados; el único SQL escrito a mano es DDL y el `SELECT 1` del chequeo de salud.
* Por omisión, la instrumentación lee el `traceparent` de los pedidos que llegan y lo agrega a las llamadas que salen.
* Grafana Cloud Free incluye 50 GB de trazas por mes con 14 días de retención ([precios](https://grafana.com/pricing/)).
* Los paquetes de instrumentación están en beta (versiones 0.x); el SDK y el exportador son estables (1.x).

## Opciones consideradas

### Destino

#### Opción A: un servicio con OTLP y plan gratuito (Grafana Cloud, Honeycomb, New Relic)

* Pros: no hay nada que operar; OTLP es estándar, así que cambiar de servicio es cambiar dos variables de entorno.
* Contras: un tercero más que recibe datos; hay que filtrar qué sale.

#### Opción B: un Jaeger o Tempo propio

* Pros: los datos no salen de la infraestructura propia.
* Contras: no entra en el plan gratuito de Render: las 750 horas del mes ya las usa la API ([ADR-0036](0036-mantener-despierta-la-api.md)). Sería otro servicio que mantener, respaldar y proteger.

#### Opción C: solo registrar tiempos en el log de Render

* Pros: sin terceros.
* Contras: siete días de retención, sin relación entre la consulta y el pedido que la hizo, y sin búsqueda ni gráficos. Es reinventar las trazas a mano.

### Qué sale

#### Opción D: lista negra, borrar los atributos peligrosos conocidos

* Pros: sale todo lo útil sin pensar cada atributo.
* Contras: cada versión nueva de la instrumentación puede sumar un atributo que nadie revisó, y saldría. Falla abierto.

#### Opción E: lista blanca, exportar solo los atributos nombrados

* Pros: un atributo nuevo no sale hasta que alguien lo agrega a la lista. Falla cerrado, como pide el principio del proyecto.
* Contras: hay que mantener la lista; una traza puede salir con menos datos de los que hubieran servido.

## Decisión

Opciones A y E.

* **Qué se mide:** trazas del backend. Un tramo por pedido a la API (con la ruta como plantilla, `/api/accounts/{account_id}`), uno por consulta a la base y uno por llamada a una fuente externa. Ni métricas ni logs por OpenTelemetry por ahora, y nada en el navegador.
* **Destino:** OTLP sobre HTTP a un servicio externo, Grafana Cloud por su plan gratuito. Se configura con las variables estándar `OTEL_EXPORTER_OTLP_ENDPOINT` y `OTEL_EXPORTER_OTLP_HEADERS`. La configuración de Rinde valida el destino y se lo pasa al exportador; la cabecera, con el token, la lee el exportador directo del entorno, como secreto de Render, así que la configuración de Rinde no lo ve. Un destino con credenciales en la URL se rechaza. En producción el destino tiene que ser `https`.
* **Apagado por omisión:** sin `OTEL_EXPORTER_OTLP_ENDPOINT` no se arma nada. Así corren la CI, el entorno local y los tests, salvo los que pasan un exportador en memoria.
* **Lista blanca** (`shared/infrastructure/telemetry.py`): un exportador envuelve al real y le pasa copias de cada tramo con solo estos atributos: método, ruta, código de respuesta, tipo de error, esquema, versión del protocolo, host y puerto del servidor, motor de base, operación y texto SQL. De las excepciones sale solo el tipo. La descripción del estado (que repite el mensaje del error) se descarta.
* **El host y el puerto** se aceptan también en los tramos de la base: dicen a qué endpoint de Neon se conectó la API. No son un secreto; la contraseña nunca está en el tramo, y una prueba contra PostgreSQL lo verifica.
* **Sin propagación de contexto:** la API no lee el `traceparent` que llega ni lo agrega a lo que sale. Es el borde: un pedido de afuera no decide qué se muestrea ni se cuelga de una traza ajena, y las fuentes externas no reciben identificadores de Rinde.
* **Ni los chequeos de salud:** `/api/health` queda afuera; lo llaman Render y el Worker cada pocos minutos y solo gastaría cuota.
* **Exportación en segundo plano:** un `BatchSpanProcessor` junta los tramos y los manda en otro hilo, con el tiempo límite y los reintentos propios del exportador. Si el servicio no responde, las trazas se pierden y la API sigue igual. Al apagarse, la API manda lo que quedó en la cola.
* **Muestreo:** se guarda todo; el tráfico de Rinde es chico. Si llegara a la cuota, se baja con la variable estándar `OTEL_TRACES_SAMPLER=traceidratio` y `OTEL_TRACES_SAMPLER_ARG`, sin cambiar código.
* **Convenciones estables:** se piden los nombres estables de HTTP y de base de datos (`OTEL_SEMCONV_STABILITY_OPT_IN=http,database`). Si esa variable no se aplicara, los tramos saldrían con los nombres viejos, que la lista blanca no reconoce: sin atributos, nunca con uno de más.

## Consecuencias

* Positivas:
  * Se puede ver en producción qué consulta o qué fuente hizo lento un pedido, y en qué endpoint fallan los errores 5xx.
  * Cambiar de servicio es cambiar dos variables: el código no conoce a Grafana.
  * Lo que sale está escrito en una lista corta, revisable en una auditoría, y probado: los tests verifican que no salen la consulta de la URL, la IP, el navegador, la URL de Pwned Passwords, el mensaje de una excepción ni los valores de una consulta.
  * El dominio y la capa de aplicación no conocen OpenTelemetry; import-linter lo verifica.
* Negativas / trade-offs aceptados:
  * Un tercero más recibe datos técnicos (rutas, tiempos, SQL sin valores, identificadores internos en las rutas). No reciben datos personales ni financieros. Se suma a la lista de terceros del [modelo de amenazas](../modelo-de-amenazas.md).
  * La instrumentación está en beta: una actualización puede cambiar nombres de atributos. Por la lista blanca, el efecto sería perder datos, no filtrarlos; los tests de los atributos esperados lo detectan en el PR de Dependabot.
  * Algo de CPU y memoria en una instancia chica. Se acepta: el procesamiento por lotes es el modo recomendado para producción, y el muestreo queda como palanca.
  * Las trazas se guardan 14 días en el plan gratuito.
  * Mientras nadie cargue las variables en Render, no hay trazas: la puesta en marcha está en [docs/trazas.md](../trazas.md).
* Qué lo haría revisar:
  * Si Grafana Cloud cambia su plan gratuito o sus condiciones de datos.
  * Si hace falta medir el navegador (Web Vitals): eso necesita otra decisión, porque el token no puede estar en el frontend.
  * Si se quieren alertas por latencia o por errores: las métricas por OpenTelemetry serían el paso siguiente.
