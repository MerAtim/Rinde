# ADR-0049: Fuzzing de la importación con Atheris, en Python 3.14

* **Estado:** Aceptado
* **Fecha:** 2026-12-23

## Contexto

Los archivos que sube el usuario (CSV y resúmenes PDF) son la entrada menos confiable de la app. Hoy los cubren las pruebas de propiedades con Hypothesis (ADR-0047): en cada corrida le tiran a cada lector unos cientos de archivos al azar y exigen un extracto válido o un error del dominio con su código.

Eso no es fuzzing continuo. Un fuzzer guiado por cobertura corre cientos de miles de entradas, guarda las que recorren código nuevo y las muta: llega a caminos que un generador al azar casi nunca toca. OpenSSF Scorecard marca `Fuzzing` en 0.

Restricciones:

* El backend usa Python 3.15. Atheris, el fuzzer de Google para Python que Scorecard reconoce, publica paquetes solo hasta 3.14 y solo para Linux. Instrumenta el bytecode, que cambia en cada versión: no alcanza con compilarlo a mano.
* El dominio de la importación usa solo la biblioteca estándar y no usa nada propio de 3.15.

## Opciones consideradas

| Opción | A favor | En contra |
|---|---|---|
| A. Atheris en Python 3.14, en un workflow aparte | Fuzzing guiado por cobertura sobre libFuzzer; Scorecard lo reconoce; el código del dominio es el mismo que corre en producción | Otro intérprete que el de producción; el dominio tiene que seguir siendo compatible con 3.14 |
| B. HypoFuzz sobre los tests de Hypothesis, en 3.15 | Mismo intérprete; reusa los tests que ya existen | Scorecard no lo reconoce; otra herramienta más que mantener |
| C. ClusterFuzzLite u OSS-Fuzz | El estándar de la industria | Usan Atheris por dentro, con el mismo límite de versión; OSS-Fuzz es para proyectos con muchos usuarios |
| D. Esperar a que Atheris soporte 3.15 | Sin nada nuevo | La entrada menos confiable sigue sin fuzzing continuo |

## Decisión

**A.**

* `backend/fuzz/` tiene un arnés por lector: `fuzz_csv.py` y `fuzz_macro_pdf.py`. Los dos exigen lo mismo que los tests de propiedades: un extracto que cumpla las invariantes (`invariants.py`) o un error del dominio. Cualquier otra excepción es un hallazgo.
* Cada arnés recibe un formato que se puede escribir a mano. El de CSV toma la configuración del primer byte y el archivo del resto. El de Macro toma un renglón por palabra (`arriba x0 x1 texto`) y separa las páginas con un salto de página.
* Arrancan de semillas (`backend/fuzz/seeds/`): archivos válidos de los que el fuzzer parte para mutar, como recomienda OSS-Fuzz. Sin ellas, el lector de CSV no llegaba a leer una fecha en millones de intentos, porque las expresiones regulares corren en C y no le dan pistas.
* `.github/workflows/fuzzing.yml` corre cada arnés dos minutos en los PR y en los push a `main` que tocan el dominio de la importación, el kernel compartido o los arneses, y quince minutos una vez por semana. Si algo falla, la entrada queda como artefacto del workflow durante 30 días.
* Atheris va fijado con el hash de cada paquete en `backend/fuzz/requirements.txt`, fuera del proyecto de uv porque corre con otro intérprete. Dependabot lo actualiza.
* No es un chequeo obligatorio de `main`: solo corre si cambian esos archivos, y un chequeo obligatorio que no corre deja el PR esperando para siempre.
* Se comprobó que los arneses detectan fallas: con un error plantado, cada uno lo encontró, guardó la entrada y terminó con error.

## Consecuencias

**Positivas:**

* Los dos lectores reciben cientos de miles de entradas por corrida, guiadas por la cobertura.
* `Fuzzing` de Scorecard pasa de 0 a medirse.
* Si un cambio en el dominio usa algo propio de 3.15, el workflow falla y lo muestra.

**Negativas y riesgos aceptados:**

* **Otro intérprete:** se fuzzea con 3.14 y producción corre 3.15. La lógica de lectura es la misma; una diferencia del intérprete en `csv`, `re` o `decimal` no la vería. Se pasa a 3.15 cuando Atheris publique soporte.
* **El PDF en sí no se fuzzea:** sacar las palabras del PDF lo hace una biblioteca de terceros. Ese tramo corre en un proceso aislado con tope de memoria, CPU y tiempo (ADR-0031).
* **El corpus no se guarda entre corridas:** cada una arranca de las semillas. Guardarlo en la caché permitiría que otro workflow la siembre; con corridas cortas, lo que se pierde es poco.

## Referencias

* [Atheris](https://github.com/google/atheris)
* [libFuzzer: opciones y corpus](https://llvm.org/docs/LibFuzzer.html)
* [OSS-Fuzz: semillas y diccionarios](https://google.github.io/oss-fuzz/getting-started/new-project-guide/#seed-corpus)
* [OpenSSF Scorecard: Fuzzing](https://github.com/ossf/scorecard/blob/main/docs/checks.md#fuzzing)
