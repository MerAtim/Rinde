# ADR-0048: Versiones numeradas con release-please y una GitHub App propia

* **Estado:** Aceptado
* **Fecha:** 2026-12-22

## Contexto

Rinde se despliega en forma continua: cada integración a `main` llega a producción, y la API informa el commit que corre (`RINDE_VERSION`, que el CD verifica). No había versiones con número: ningún tag ni Release, y el `0.1.0` de `pyproject.toml` y `package.json` nunca había cambiado.

Sin versiones, quien audita o usa la app no tiene un historial legible de qué cambió y cuándo; solo la lista de commits. OpenSSF Scorecard marca `Signed-Releases` como no aplicable.

Restricciones:

* `main` solo acepta cambios por PR con la CI en verde (ADR-0004). Un cambio de versión también.
* Un PR o un push hecho con `GITHUB_TOKEN` no dispara workflows: la CI no correría y el PR no se podría integrar.
* Los commits ya siguen Conventional Commits, validados en local y en CI.

## Opciones consideradas

**Cómo numerar**

| Opción | A favor | En contra |
|---|---|---|
| A. release-please | Estándar, mantenido por Google; calcula la versión con SemVer a partir de los commits y abre un PR con la versión y el CHANGELOG, que pasa por la CI como cualquier otro | Necesita un token que no sea `GITHUB_TOKEN`; no regenera los lockfiles |
| B. semantic-release o python-semantic-release | Muy usados | Publican directo sobre la rama, sin PR: chocan con la protección de `main` |
| C. Workflow manual que crea el tag y la Release | Sin credenciales nuevas | Sin CHANGELOG en el repositorio; la versión de los manifiestos queda desfasada; depende de acordarse de correrlo |

**Con qué credencial**

| Opción | A favor | En contra |
|---|---|---|
| D. Una GitHub App propia, solo para versiones | Instalada solo en este repositorio, con permisos de contenido, PR e issues (release-please reconoce su PR por una etiqueta); sus tokens duran una hora; se revoca sin tocar nada más | Una App y una clave privada más que cuidar |
| E. Reusar la App del auto-merge (ADR-0015) | Nada nuevo que crear | Su clave es secreto de Dependabot y no llega a este workflow; mezcla dos usos en una sola identidad |
| F. Un token personal (PAT) | Rápido | Atado a una persona, vence y las acciones aparecen como suyas |

## Decisión

**A con D.**

* `.github/workflows/versiones.yml` corre release-please en cada integración a `main`. Abre o actualiza un PR `chore: publicar la versión X.Y.Z` con la versión en `pyproject.toml` y `package.json` y la entrada nueva de `CHANGELOG.md`. Al integrar ese PR se crean el tag `vX.Y.Z` y la Release.
* La versión es una sola para todo el monorepo (`release-type: simple`), y arranca en 1.0.0: todas las fases del roadmap ya están en producción. Lo anterior queda resumido como 0.1.0 en el CHANGELOG.
* Después de release-please, el mismo job regenera `uv.lock` y `openapi.json`, actualiza los dos campos de versión de `package-lock.json` (sin regenerarlo, para no depender de la versión de npm de la máquina) y sube todo a la rama del PR en un commit aparte. Sin eso, la CI del PR fallaría en `uv sync --locked`, `npm ci` y el chequeo del contrato.
* El CHANGELOG lista solo `feat`, `fix`, `perf` y `revert`, con títulos en español. El resto (documentación, pruebas, CI, dependencias) queda en el historial de commits.
* Cada Release lleva el código fuente empaquetado y su firma de Sigstore (`.sigstore.json`), con la procedencia SLSA de este workflow, igual que la imagen (ADR-0043). Se verifica con `gh attestation verify rinde-vX.Y.Z.tar.gz --repo MerAtim/Rinde`.
* Los secretos de la App (`VERSIONES_APP_CLIENT_ID` y `VERSIONES_APP_PRIVATE_KEY`) viven en el entorno `versiones`, que solo acepta `main`. `GITHUB_TOKEN` sigue en solo lectura: lo que escribe lo hace la App, con un token de una hora pedido con los permisos justos para cada paso.
* Para fijar el número de una versión (por ejemplo, la primera, si solo entraron commits que no van al CHANGELOG), un commit lleva en su pie la línea `Release-As: X.Y.Z`. Ese commit tiene que cambiar algún archivo: la integración por rebase descarta los commits vacíos, y la marca no llega a `main`.
* Las excepciones a las convenciones son las mismas que con Dependabot: la rama `release-please--branches--main` tiene el nombre que fija la herramienta, y los commits de la App, como los de cualquier bot, no pasan por el validador de mensajes.

## Consecuencias

**Positivas:**

* Cada versión dice qué cambió, en español, y queda atada a un tag y a un paquete firmado.
* El ritmo lo marca quien integra el PR de versión: se puede juntar varios cambios en una versión o publicar uno solo.
* `Signed-Releases` de Scorecard pasa de no aplicable a medirse, con firma en cada Release.

**Negativas y riesgos aceptados:**

* **Clave privada filtrada:** permite pedir tokens que escriben en este repositorio y abren PR. La App se instala solo acá, el entorno `versiones` solo entrega la clave a `main`, y la regla de `main` sigue exigiendo PR y CI aunque el token sea válido. Se rota desde la configuración de la App.
* El despliegue sigue siendo continuo: producción corre `main`, que puede ir adelante de la última versión publicada. La versión numera hitos; el commit exacto lo informa la API.
* release-please escribe el título de los cambios incompatibles con su texto fijo en inglés y un símbolo de advertencia, que el estilo del proyecto no usa. Se acepta: una app web sin clientes externos rara vez tiene cambios incompatibles.
* Si release-please actualiza su PR, rehace la rama y el commit de los lockfiles se vuelve a generar en la misma corrida.

## Referencias

* [release-please](https://github.com/googleapis/release-please) y [release-please-action](https://github.com/googleapis/release-please-action)
* [Semantic Versioning 2.0.0](https://semver.org/lang/es/)
* [Triggering a workflow from a workflow](https://docs.github.com/en/actions/using-workflows/triggering-a-workflow#triggering-a-workflow-from-a-workflow)
* [OpenSSF Scorecard: Signed-Releases](https://github.com/ossf/scorecard/blob/main/docs/checks.md#signed-releases)
