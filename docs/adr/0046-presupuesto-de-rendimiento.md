# ADR-0046: Presupuesto de rendimiento con Lighthouse CI

* **Estado:** Aceptado
* **Fecha:** 2026-12-21

## Contexto

Nada impedía que la carga inicial empeorara de a poco: una dependencia nueva, un componente pesado importado de forma estática o una imagen sin tamaño. El build solo avisaba que el chunk principal pasa de 500 kB, sin frenar nada.

La primera pantalla que ve alguien nuevo es el ingreso (`/login`), y su JavaScript es el armazón de toda la app: React, React Aria, el router, TanStack Query e i18next. Las pantallas con sesión ya se descargan aparte (`lazy`), y el gráfico del inicio también.

Hechos medidos el 2026-12-21 sobre `/login`, con el perfil por omisión de Lighthouse (celular de gama media con 4G lenta simulada):

* Rendimiento 97, accesibilidad 100, buenas prácticas 96.
* FCP (primer contenido pintado) 0,9 s; LCP (mayor elemento visible) 2,47 s; TBT (bloqueo del hilo principal) unos 20 ms.
* JavaScript: 227 kB transferidos; Lighthouse estima que el ingreso no usa unos 117 kB de eso.
* CLS (cuánto salta el contenido mientras carga) de 0,116, por encima del 0,1 que Google considera bueno. La causa: la tarjeta de ingreso está centrada en vertical y cambia de alto cuando la letra de reserva se reemplaza por Lexend y Google Sans Flex. Con las tipografías bloqueadas, el CLS baja a 0,024.
* Las tres corridas dan casi los mismos números: la simulación es estable. En la CI, el LCP sale unos 150 ms más alto; el resto coincide.

## Opciones consideradas

**Herramienta**

| Opción | A favor | En contra |
|---|---|---|
| A. Lighthouse CI (`@lhci/cli`) | Herramienta oficial de Google; mide tiempos, CLS, peso por tipo de recurso y las categorías; corre en la CI con el Chromium de Playwright | Suma unas 3200 líneas al lockfile (solo de desarrollo); los tiempos son simulados, no de usuarios reales |
| B. Límite de bytes del bundle (`size-limit` o similar) | Rápido y determinista | Solo mira bytes: no ve el CLS, que fue justo el problema encontrado |
| C. PageSpeed Insights sobre producción | Sin dependencias | Mide después de desplegar, no antes; depende del plan gratuito de Render dormido |
| D. Sin presupuesto | Nada que mantener | La regresión se descubre tarde o nunca |

**Qué hacer con el CLS**

| Opción | A favor | En contra |
|---|---|---|
| E. Letras de reserva ajustadas (`size-adjust` y overrides sobre Arial) | No descarga nada; es la técnica que recomienda Chrome | Depende de que el sistema tenga Arial o Liberation Sans; en Android cae a la siguiente de la lista |
| F. Precargar las tipografías (`preload`) | La letra llega antes del primer pintado | Google Sans Flex latina pesa 136 kB y Lexend 40 kB: compiten con los 227 kB de JavaScript y retrasan la pantalla |
| G. `font-display: optional` | Elimina el salto por completo | En la primera visita con red lenta no se vería la identidad tipográfica (ADR-0006) |
| H. Subir el umbral de CLS | Nada que cambiar | Esconde un problema real para quien entra desde el celular |

## Decisión

Se eligen **A** y **E**.

* `frontend/lighthouserc.json` corre Lighthouse tres veces sobre `/login`, servido por `vite preview` desde el build de producción, y toma la mediana.
* La CI lo corre en el job de frontend, después de los e2e, con el Chromium de la imagen de Playwright. También se corre a mano con `scripts/check-frontend.sh lighthouse`.
* No entra en el pre-push: tarda casi un minuto y la CI lo corre en cada cambio.
* Los informes se guardan como artefacto de la corrida. No se suben al almacenamiento público temporal de Lighthouse CI.

Límites, con su porqué:

| Medida | Límite | Hoy | Por qué ese valor |
|---|---|---|---|
| Rendimiento | 90 o más | 97 | Es el umbral de "bueno" de Lighthouse |
| Accesibilidad | 100 | 100 | Ya se cumple; las pantallas enteras pasan axe en los e2e |
| Buenas prácticas | 90 o más | 96 | Lo que baja es el 404 de `/api/auth/me`: `vite preview` no tiene backend |
| FCP | 1,8 s | 0,9 s | Umbral de "bueno" de Web Vitals |
| LCP | 3 s | 2,47 s local, 2,61 s en la CI | El umbral de "bueno" es 2,5 s, y la CI ya lo pasa por el entorno: con ese límite fallaría sin que cambie nada. El control fino lo hace el peso del JavaScript |
| TBT | 200 ms | unos 20 ms | Umbral de "bueno" de Lighthouse |
| CLS | 0,1 | 0,024 | Umbral de "bueno" de Web Vitals |
| JavaScript transferido | 250 kB | 227 kB | Un 10 % de margen: una dependencia mediana importada de forma estática lo pasa |
| CSS transferido | 15 kB | 9,6 kB | Margen para crecer sin que pase inadvertido |
| Total transferido | 280 kB | 248 kB | Sin contar las tipografías, que el service worker guarda |
| Recursos de terceros | 0 | 0 | La CSP ya los prohíbe; esto lo hace visible antes |

Se comprobó que los límites frenan de verdad. Con el de JavaScript en 200 kB, la aserción falló con el valor medido (227 kB). El CLS de 0,116 también hizo fallar la corrida antes de la letra de reserva.

## Consecuencias

* Un cambio que agrande la carga inicial o haga saltar el ingreso no se integra sin que se vea y se decida.
* La letra de reserva ajustada beneficia a cualquiera con Arial o Liberation Sans (Windows, macOS y la mayoría de los Linux). En Android se usa la siguiente fuente de la lista, como antes.
* Los tiempos son de laboratorio. No reemplazan medir a usuarios reales (RUM), que hoy no se hace para no sumar scripts de terceros.
* Solo se mide `/login`. Las pantallas con sesión necesitan la API, y su peso propio ya se descarga aparte.
* Queda una mejora posible: cargar aparte el marco de la app y el inicio bajaría el JavaScript del ingreso de 228 a 180 kB. No se hace ahora porque el service worker guarda para usar sin conexión solo lo que se carga de entrada (ADR-0039), y habría que rehacer esa lista.
