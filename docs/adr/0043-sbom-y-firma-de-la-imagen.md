# ADR-0043: SBOM y firma de la imagen de la API con atestaciones de GitHub

* **Estado:** Aceptado
* **Fecha:** 2026-12-19

## Contexto

El CD construye la imagen de la API, la escanea con Trivy, la publica en GHCR y le pide a Render que despliegue ese digest ([ADR-0005](0005-hosting-gratuito.md)). Faltaban dos cosas, anotadas como riesgo pendiente en el [modelo de amenazas](../modelo-de-amenazas.md):

* **La lista de componentes (SBOM).** Sin ella, cuando se publica una vulnerabilidad nueva no hay un registro de qué versión de cada paquete lleva cada imagen desplegada; hay que reconstruirlo.
* **La firma.** Nada prueba que la imagen del registro salió de este repositorio y de este workflow. Si alguien con acceso al registro reemplaza una imagen, el despliegue no lo nota.

La guía de referencia es SLSA (niveles de garantía para la cadena de suministro): el nivel 2 pide procedencia firmada por la plataforma de build, y el nivel 3 que la firma no la pueda falsificar el propio build.

Restricciones:

* Sin presupuesto ni infraestructura propia de claves.
* El repositorio es público.
* Render despliega a partir de una URL de imagen y no verifica firmas.

Hechos verificados el 2026-12-19:

* Las atestaciones de GitHub (`actions/attest`) son gratuitas en repositorios públicos. Firman con un certificado de Sigstore de minutos, emitido para la identidad OIDC del workflow, sin claves que guardar. En un repositorio público usan la instancia pública de Sigstore, con registro de transparencia (Rekor).
* `actions/attest` v4 hace las dos cosas: procedencia SLSA sin parámetros y SBOM con `sbom-path`, en SPDX o CycloneDX de hasta 16 MB.
* Trivy, que el CD ya instala con checksum verificado, genera el SBOM en CycloneDX. Sobre la imagen de producción dio 150 componentes (los paquetes de Debian y los de Python) en 270 KB.
* `gh attestation verify` comprueba la firma y además el repositorio, el workflow que firmó, la rama, el commit y si el runner era de GitHub.
* El paquete de GHCR es público: cualquiera puede verificar sin credenciales.

## Opciones consideradas

### Cómo firmar

| | A. Atestaciones de GitHub | B. Cosign directo | C. Cosign con clave propia | D. No firmar |
| --- | --- | --- | --- | --- |
| Claves que guardar | Ninguna | Ninguna (sin clave, con OIDC) | Una clave privada, en un secreto | Ninguna |
| Herramienta nueva | Acción oficial de GitHub | Instalador de Sigstore, de terceros | Lo mismo | Nada |
| Verificación | `gh attestation verify`, ya en los runners | `cosign verify` con las opciones de identidad a mano | `cosign verify --key` | No hay |
| Procedencia SLSA | La genera sola | Hay que armarla o sumar otra acción | Lo mismo | No |
| Si se filtra algo | El certificado vence en minutos | Igual | Hay que rotar la clave y reemitir firmas | Nada que filtrar, nada que probar |

### Formato y origen del SBOM

| | E. CycloneDX con Trivy, sobre la imagen | F. SPDX con Syft, sobre la imagen | G. Desde el lockfile |
| --- | --- | --- | --- |
| Qué ve | Lo que de verdad lleva la imagen, sistema incluido | Igual | Solo Python; no ve los paquetes de Debian |
| Herramienta nueva | Ninguna, Trivy ya está | Otra acción o binario | Ninguna |
| Estándar | OWASP CycloneDX, el mismo vocabulario que el registro de seguridad | ISO/IEC 5962 | Depende |

## Decisión

**A y E.** El CD genera el SBOM con Trivy sobre la imagen ya escaneada y, después de publicarla, firma dos atestaciones sobre su digest: la procedencia SLSA y el SBOM. El job de migraciones, antes de tocar la base, verifica las dos con `gh attestation verify` y exige que las haya firmado `cd.yml` de este repositorio, desde `main`, con el mismo commit y en un runner de GitHub. Si algo no coincide, no se migra ni se despliega.

Se firma el digest y no la etiqueta: el digest identifica el contenido y no se puede mover. Render recibe ese mismo digest, así que lo que despliega es exactamente lo que se verificó.

Se elige A sobre B porque da el mismo resultado (Sigstore sin claves) con una acción oficial, genera la procedencia sin pasos extra y la verificación ya viene en los runners. Se elige E porque Trivy ya está, ve lo mismo que el escaneo de vulnerabilidades y CycloneDX es el formato de OWASP.

## Consecuencias

**Positivas:**

* Se cierra el riesgo 6 del modelo de amenazas. Una imagen cambiada en el registro, o construida fuera de este workflow, no pasa la verificación y el despliegue se frena antes de migrar.
* Cada imagen desplegada tiene su lista de componentes firmada: ante una vulnerabilidad nueva se sabe al instante si la imagen la lleva.
* Cualquiera puede comprobarlo sin credenciales (ver abajo). La firma queda en el registro público de transparencia de Sigstore.
* Nivel 2 de SLSA en la construcción: procedencia firmada por la plataforma, no por un secreto del proyecto.

**Negativas y riesgos aceptados:**

* **No es SLSA 3.** La firma se hace en el mismo job que construye; un paso comprometido de ese job podría firmar algo propio. Llegar a 3 pide construir en un workflow reutilizable aislado. Se acepta: el job solo corre en `main`, con acciones fijadas por SHA, y la verificación exige ese workflow y ese commit.
* **Render no verifica.** La verificación la hace el CD justo antes de mandar el digest. Si alguien con acceso a la cuenta de Render despliega otra imagen a mano, nada lo frena; eso lo protege el acceso a Render, no esta decisión.
* **El frontend no se firma.** Se compila y se publica en Cloudflare en el mismo job, sin registro de por medio: no hay un paso donde verificar. Su cadena la cubren la auditoría de npm y el lockfile.
* **Se depende de Sigstore y de la API de GitHub.** Si no responden, el despliegue falla en lugar de seguir sin firma: es a propósito.
* **Un `workflow_dispatch` desde otra rama no despliega**, porque la verificación exige `main`. También es a propósito.
* El SBOM se publica: cualquiera ve qué versiones usa la API. El repositorio y el lockfile ya son públicos, así que no se expone nada nuevo.

## Cómo verificar una imagen

Con la CLI de GitHub, sobre el digest que informa la corrida del CD:

```sh
gh attestation verify oci://ghcr.io/meratim/rinde-api@sha256:<digest> \
  --repo MerAtim/Rinde \
  --signer-workflow MerAtim/Rinde/.github/workflows/cd.yml \
  --source-ref refs/heads/main
```

Para el SBOM se agrega `--predicate-type https://cyclonedx.org/bom`; con `--format json` se obtiene la lista completa dentro de `verificationResult.statement.predicate`.

## Referencias

* [SLSA v1.0: niveles de construcción](https://slsa.dev/spec/v1.0/levels)
* [Artifact attestations de GitHub](https://docs.github.com/en/actions/security-for-github-actions/using-artifact-attestations/using-artifact-attestations-to-establish-provenance-for-builds)
* [actions/attest](https://github.com/actions/attest)
* [CycloneDX](https://cyclonedx.org/)
* [Trivy: SBOM](https://trivy.dev/latest/docs/supply-chain/sbom/)
