# ADR-0041: La imagen de Playwright de la CI se actualiza con Dependabot, en el mismo PR que la biblioteca

* **Estado:** Aceptado
* **Fecha:** 2026-12-18

## Contexto

[ADR-0019](0019-navegador-de-ci-en-contenedor.md) hizo correr el job de frontend y los flujos críticos dentro de la imagen oficial de Playwright, fijada por versión y por digest. La versión de la imagen tiene que ser la de `@playwright/test`. Si no coinciden, el navegador de la imagen puede no ser el que espera la biblioteca. Dependabot subía la biblioteca pero no la imagen, que estaba escrita dos veces en `ci.yml`, así que el salto se hacía a mano.

Al revisarlo apareció un error: el paso que compara las dos versiones nunca cortó. Dentro de un contenedor, GitHub Actions usa `sh` como shell por omisión, y `sh` no conoce `[[`. El paso imprimía `[[: not found` y terminaba en verde. Desde el PR que subió `@playwright/test` a 1.65.2, la CI corría con la imagen 1.65.1 sin que nadie lo viera. Los tests pasaban porque las dos versiones de parche usan el mismo navegador, pero con una versión menor eso ya no se cumpliría.

Restricciones:

* La imagen sigue fijada por digest, con el mismo criterio que las acciones de terceros.
* Sin permisos nuevos para las automatizaciones: la GitHub App del auto-merge no puede escribir workflows ([ADR-0015](0015-auto-merge-de-dependabot.md)), y así tiene que seguir.
* `container.image` no lee variables de entorno, pero sí las salidas de un job anterior (`needs`).

## Opciones consideradas

### Opción A: seguir a mano, con el chequeo arreglado

* Pros: no cambia nada más.
* Contras: cada salto de Playwright frena un PR de Dependabot hasta que alguien busca el digest nuevo y lo pega en dos lugares.

### Opción B: un workflow que corrija el PR de Dependabot

Ante un PR que sube `@playwright/test`, buscar el digest de la imagen nueva en el registro y pushear el cambio a la rama de Dependabot.

* Pros: la versión de la imagen sigue a la biblioteca en el acto.
* Contras: un job con permiso de escritura que corre sobre PR ajenos. Para tocar `ci.yml` necesitaría además permiso sobre los workflows, y un push hecho con `GITHUB_TOKEN` no dispara la CI. Es código propio que reemplaza algo que la herramienta estándar ya sabe hacer.

### Opción C: la imagen en un Dockerfile y un grupo de Dependabot que abarca npm y docker (elegida)

La imagen se declara una sola vez, en la línea `FROM` de `ci/playwright/Dockerfile`, que nunca se construye. Dependabot ya actualiza versión y digest en los Dockerfile del backend y del frontend. Un `multi-ecosystem-groups` junta en un solo PR las actualizaciones de npm del frontend y las de ese Dockerfile.

* Pros: configuración documentada de Dependabot, sin código ni permisos nuevos. La imagen queda escrita una sola vez.
* Contras: la CI necesita un job más, de unos segundos, que lea la línea `FROM` y se la pase a los otros dos. Microsoft puede publicar la imagen unos días después que la biblioteca, y esa semana el PR solo sube la biblioteca.

## Decisión

Opción C.

* `ci/playwright/Dockerfile` tiene solo la línea `FROM` con la imagen fijada por versión y digest. No va bajo `.github/`: ver la corrección al final.
* El job `imagen-playwright` la lee y la valida contra un patrón estricto (registro de Microsoft, versión, `-noble` y digest de 64 caracteres) antes de pasarla a `container.image` y a `docker run`. El valor sale de un archivo del repositorio y termina en la configuración del contenedor: se valida como cualquier entrada.
* El grupo `frontend` de Dependabot reúne la entrada de npm de `/frontend` y la de docker de `/ci/playwright`. El horario y el mensaje de commit pasan al grupo, como exige Dependabot. Siguen afuera los saltos mayores de npm.
* El job de frontend corre con `bash` por omisión, y el paso de comparación corta de verdad si las versiones difieren (ver las correcciones al final).
* Se borra el paso que comparaba las dos copias de la imagen en `ci.yml`: ya hay una sola.

## Consecuencias

* Positivas:
  * El salto de Playwright llega en un solo PR que pasa la CI sin tocarlo.
  * La comparación de versiones vuelve a proteger, y la imagen queda alineada con la 1.65.2 que ya estaba instalada.
* Negativas y costos aceptados:
  * Un job más en la CI, que agrega unos segundos antes del frontend y de los contenedores.
  * zizmor no ve a través de la expresión de `container.image` y la marca como imagen sin fijar. Se silencia en esa línea con el motivo: el job anterior rechaza toda imagen sin digest.
  * Si la imagen nueva sale después que la biblioteca, ese PR falla en la comparación con el motivo a la vista, y se espera a la semana siguiente o se sube la imagen a mano.
* Riesgos y cómo se mitigan:
  * **Dependabot no reconoce el formato de las etiquetas de Playwright** (`v1.65.2-noble`). Se vería como un PR de npm sin la imagen, y el chequeo corta. Si pasa, se vuelve a la opción A con el chequeo arreglado.
  * **El auto-merge no reconoce un PR de varios ecosistemas.** `dependabot/fetch-metadata` puede no informar el tipo de actualización, y entonces el auto-merge no se activa. El error es seguro: el PR queda para revisar a mano.

## Corrección después de la primera corrida (2026-12-19)

La primera corrida de Dependabot con esta configuración mostró tres cosas:

* **Reconoce las etiquetas de Playwright** (`v1.65.2-noble` a `v1.66.1-noble`) y arma el cambio. Ese riesgo no se dio.
* **GitHub rechazó el PR** con un 400, "The request contains invalid or unauthorized changes". El Dockerfile estaba en `.github/playwright/`. Varios reportes en dependabot-core describen el mismo rechazo para todo ecosistema que no sea el de acciones cuando el archivo está bajo `.github/`. La documentación de GitHub no lo menciona. Se movió a `ci/playwright/`.
* **La biblioteca y la imagen pueden llegar con parches distintos.** En la misma corrida, npm propuso `@playwright/test` 1.66.0, porque la 1.66.1 todavía estaba en el período de espera de npm. En cambio, docker propuso la imagen 1.66.1: el registro de Microsoft no publica fechas y la espera no se aplica. La comparación pasa a ser por versión menor (revertido en la segunda corrección). Playwright cambia de navegador en las versiones menores. Si un parche lo cambiara, las pruebas de navegador fallan con "Executable doesn't exist": se pierde el mensaje claro, no la protección.

## Segunda corrección: la misma versión exacta, sin espera para Playwright (2026-12-19)

La comparación por versión menor resultó un error. El primer PR del grupo trajo la imagen 1.66.1 y `@playwright/test` 1.66.0, pasó la comparación y falló en las pruebas de navegador: "Executable doesn't exist at /ms-playwright/chromium_headless_shell-1259". La 1.66.1 ya trae otro navegador. La protección funcionó como se esperaba, pero el supuesto de que los parches no cambian el navegador era falso.

La causa es la espera de Dependabot: desde julio de 2026, una versión nueva de npm se propone recién a los 3 días de publicada. La imagen no tiene esa espera, porque el registro de Microsoft no publica fechas. Cada vez que Playwright saca una versión, la imagen llega antes que la biblioteca.

Decisión:

* **`@playwright/test` queda fuera de la espera.** La espera protege de una versión maliciosa que se descubre en los primeros días. Acá protege poco: la imagen de esa misma versión, con el navegador que ejecuta las pruebas, ya entra sin esperar. Playwright solo corre en la CI, en trabajos sin secretos, y lo publica Microsoft.
* **La espera de 3 días queda escrita** en la entrada de npm, aunque es la de GitHub por omisión: así se ve qué protección hay y qué queda afuera.
* **La comparación vuelve a ser exacta.**

Alternativa descartada: dejar la espera y arreglar a mano los PR en los que no coincidan las versiones. Es el paso manual que este ADR quería sacar.

## Supuestos y datos faltantes

* La documentación de Dependabot no dice si una entrada de un grupo multiecosistema admite `ignore`. El esquema oficial de `dependabot.yml` lo permite, y el archivo se valida contra él.
* No se puede probar antes del merge: Dependabot lee la configuración solo desde `main`. Se verifica con la próxima corrida (Insights, Dependency graph, Dependabot) y con el primer PR del grupo.

## Referencias

* GitHub, actualizaciones multiecosistema de Dependabot: https://docs.github.com/en/code-security/how-tos/secure-your-supply-chain/secure-your-dependencies/configuring-multi-ecosystem-updates
* GitHub, espera por omisión de Dependabot: https://github.blog/changelog/2026-07-14-dependabot-version-updates-introduce-default-package-cooldown/
* dependabot-core, un reporte del rechazo bajo `.github/`: https://github.com/dependabot/dependabot-core/issues/17252
* GitHub, contextos disponibles en `jobs.<job_id>.container`: https://docs.github.com/en/actions/reference/workflows-and-actions/contexts#context-availability
* [ADR-0019](0019-navegador-de-ci-en-contenedor.md), [ADR-0015](0015-auto-merge-de-dependabot.md).
