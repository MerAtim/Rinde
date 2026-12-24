# Cómo contribuir

Gracias por tu interés en Rinde. Esta guía explica cómo reportar un problema, proponer una mejora y preparar un cambio para que se pueda integrar.

## Reportar un error o proponer una mejora

Abrí un [issue](https://github.com/MerAtim/Rinde/issues) con:

* qué hiciste, qué esperabas y qué pasó;
* en qué pantalla o endpoint, y con qué navegador si es del frontend;
* si podés, los pasos para reproducirlo.

Los issues se responden dentro de los 14 días: se confirma si es un error, se etiqueta y, si no se va a hacer, se explica por qué. Los reportes y su discusión quedan públicos en el historial de issues.

**Una vulnerabilidad no va en un issue:** se reporta en privado, como explica [SECURITY.md](SECURITY.md).

## Preparar el entorno

Los pasos para correr el proyecto están en [Cómo correrlo](README.md#cómo-correrlo). Después de clonar, activá los hooks, que corren los mismos chequeos que la CI:

```bash
git config core.hooksPath .githooks
```

## Preparar un cambio

* **Rama:** `<tipo>/<issue opcional>-<descripcion>`, en español sin tildes ni ñ, por ejemplo `correccion/42-saldo-en-dolares`. Los tipos son `funcionalidad`, `correccion`, `refactor`, `rendimiento`, `pruebas`, `documentacion`, `ci` y `mantenimiento` ([ADR-0004](docs/adr/0004-estrategia-de-ramas.md)).
* **Commits:** [Conventional Commits](https://www.conventionalcommits.org/es/v1.0.0/) con la descripción en español. Cada commit compila y pasa los tests por sí solo.
* **Pull request:** contra `main`. Se integra por rebase cuando la CI está en verde.
* **Decisiones difíciles de revertir:** una tecnología, un patrón o una restricción nueva llevan un [ADR](docs/adr/README.md) con las alternativas y sus costos.
* **Documentación:** si el cambio agrega o modifica algo que se ve o se usa, el README se actualiza en el mismo PR.

## Política de tests

Todo cambio de comportamiento llega con sus tests en el mismo pull request. Un PR sin tests para lo que cambia no se integra.

* **Funcionalidad nueva:** tests en cada capa que toca. Dominio y casos de uso con pytest; endpoints con tests de integración contra PostgreSQL; componentes con Vitest y Testing Library, con un test de interacción y otro de accesibilidad con axe-core; y un flujo de punta a punta con Playwright si cambia lo que hace la persona.
* **Corrección de un error:** un test que falla sin la corrección y pasa con ella.
* **Endpoint nuevo:** un test que comprueba que una persona no puede leer ni modificar los datos de otra.
* **Cobertura:** la del backend no puede bajar del 90 %; la CI corta por debajo.

Cómo correrlos:

```bash
scripts/check-backend.sh tests    # pytest con cobertura
scripts/check-frontend.sh tests   # Vitest
scripts/check-frontend.sh e2e     # Playwright
```

## Sin advertencias

El código no se integra con advertencias. Ruff, mypy en modo estricto, ESLint (con cero advertencias permitidas) y TypeScript estricto corren en cada cambio, y pytest convierte cualquier advertencia en un error. Si una advertencia viene de una dependencia y no se puede evitar, se ignora con un comentario que explica por qué.

## Licencia

Al contribuir, aceptás que tu aporte se publique con la misma licencia del proyecto, [MIT](LICENSE).
