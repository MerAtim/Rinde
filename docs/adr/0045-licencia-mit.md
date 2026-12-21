# ADR-0045: Licencia MIT

* **Estado:** Aceptado
* **Fecha:** 2026-12-21

## Contexto

El repositorio es público pero no tenía archivo de licencia. Sin licencia rige el derecho de autor completo: se puede leer el código, pero no usarlo, copiarlo ni modificarlo. OpenSSF Scorecard lo marca con 0 en el chequeo `License`.

Rinde es un proyecto personal y de portfolio. No hay una empresa detrás ni un modelo de negocio que dependa del código.

Las tipografías (Lexend y Google Sans Flex) llegan por npm desde los paquetes de Fontsource, con su propia licencia (SIL Open Font License); no están copiadas en el repositorio. Ninguna dependencia es copyleft fuerte que obligue a una licencia en particular.

## Opciones consideradas

| Opción | A favor | En contra |
|---|---|---|
| A. MIT | La más usada y la más corta; cualquiera puede reutilizar el código citando el origen; compatible con todas las dependencias | Alguien puede montar un servicio con el código sin publicar sus cambios |
| B. Apache 2.0 | Permisiva como MIT y además da una licencia explícita de patentes | Más larga; la cláusula de patentes no aporta en un proyecto sin patentes |
| C. AGPL 3.0 | Quien ofrezca el código como servicio tiene que publicar sus cambios | Espanta a quien quiere reutilizar partes; más difícil de cumplir y de explicar |
| D. Sin licencia | No se cede ningún derecho | El código público no se puede reutilizar legalmente; Scorecard lo penaliza |

## Decisión

Se elige **A, MIT**, con el titular `MerAtim`, en el archivo `LICENSE` de la raíz. La eligió la persona dueña del proyecto: el objetivo es que el código sirva de referencia y se pueda reutilizar, no protegerlo.

## Consecuencias

* Cualquiera puede usar, copiar y modificar el código, incluso con fines comerciales, si conserva el aviso de copyright y la licencia.
* El software se ofrece sin garantía, como dice la licencia. Eso no cambia las obligaciones con los datos de quienes usan la instancia de producción.
* Cambiar de licencia más adelante solo afecta a las versiones nuevas: lo publicado bajo MIT sigue bajo MIT.
* Los aportes externos, si llegan, entran bajo la misma licencia.
