# ADR-0047: Tope de los montos que se guardan y pruebas de propiedades en la importación

* **Estado:** Aceptado
* **Fecha:** 2026-12-21

## Contexto

Las columnas de montos de movimientos, cuotas, recurrentes, transferencias y líneas importadas son `NUMERIC(20, 8)`: de veinte cifras, ocho son decimales y quedan doce enteras. PostgreSQL rechaza cualquier valor de 10^12 (un billón) o más con `numeric field overflow`. Las de presupuestos son `NUMERIC(20, 2)`.

Ninguna capa controlaba ese tope antes de la base. Una revisión con Hypothesis (generación de casos al azar) de los lectores de la importación encontró dos fallas, las dos comprobadas:

* Un CSV con un monto de 29 cifras o más hacía responder 500 a `POST /api/imports`: `classify` redondea con `quantize`, y `Decimal` lanza `InvalidOperation` cuando el resultado no entra en su precisión de 28 cifras.
* Un monto de 13 cifras pasaba la vista previa y fallaba al guardarse, con el error de la base convertido en 500.

Por el mismo camino, cargar a mano un movimiento, una transferencia, una compra en cuotas, una regla recurrente o un presupuesto con un monto así terminaba igual.

En la misma revisión: los lectores aceptaban dígitos de otros alfabetos ("١٥/١٠/٢٠٢٦"), porque `\d` en Python reconoce cualquier dígito Unicode.

Lo que no falló: unos 18.000 casos al azar contra los dos lectores (bytes basura, celdas casi válidas, palabras de PDF en cualquier posición) terminaron siempre en un extracto o en un error del dominio con su código.

## Opciones consideradas

**Dónde poner el tope**

| Opción | A favor | En contra |
|---|---|---|
| A. Dentro de `Money`, al crearse | Un solo lugar | Las sumas y conversiones calculadas también son `Money`: el total de un año o un patrimonio convertido pueden pasar un billón con todo derecho, y fallarían |
| B. Un método `Money.ensure_storable()` que llama cada entidad que guarda el monto, junto a su regla de monto positivo | El tope vale solo para lo que se guarda; un código compartido (`AMOUNT_TOO_LARGE`) como los otros de `Money` | Hay que llamarlo en cada entidad (cinco hoy) |
| C. Atrapar el error de la base y traducirlo | Sin tocar el dominio | El error llega tarde, después de la vista previa; depende del texto de un error de otro sistema |
| D. Agrandar las columnas | Nada que validar | Corre el problema de lugar: siempre habrá un número que no entre |

**Cómo cubrir la importación de forma permanente**

| Opción | A favor | En contra |
|---|---|---|
| E. Pruebas de propiedades con Hypothesis, en pytest | Ya es dependencia del proyecto; corren en cada cambio; en la CI con semilla fija, para que un fallo se repita | Scorecard no lo reconoce como fuzzing |
| F. Fuzzing con Atheris o ClusterFuzzLite | Lo reconoce Scorecard; explora por cobertura de código | Otra herramienta y otro workflow para dos lectores chicos; las propiedades ya encontraron las dos fallas |

## Decisión

**B y E.**

* `MAX_STORED_AMOUNT` es 10^12 y vive en `rinde.shared.domain.money`. Un monto que se guarda tiene que ser menor en valor absoluto, y si no, sale `AMOUNT_TOO_LARGE` como 422. Se usa el mismo tope en presupuestos aunque su columna admite más: una sola regla para todos los montos que escribe una persona.
* En la importación, una línea con un monto así pasa a la lista de errores con `LINE_AMOUNT_TOO_LARGE`, como una línea con monto cero. El chequeo va antes de redondear, para que `quantize` nunca reciba un número que no puede manejar.
* Las expresiones regulares de fechas y montos de los lectores usan `re.ASCII`: solo dígitos del 0 al 9.
* `tests/unit/imports/test_properties.py` fija las propiedades: un lector solo responde con un extracto o con un error del dominio; toda línea leída tiene monto finito y distinto de cero; un monto escrito al estilo argentino se lee exacto; toda línea termina en el lote o en los errores, sea cual sea su monto. Sin el arreglo, la última propiedad encuentra la falla de `quantize` por su cuenta.

## Consecuencias

* Un billón de pesos alcanza para cualquier cuenta personal: el tope no limita un uso real.
* El dominio sabe el tamaño de una columna. Si la columna cambia, cambia también la constante; el comentario de `MAX_STORED_AMOUNT` lo dice.
* Una entidad nueva que guarde montos tiene que llamar `ensure_storable()`. Los tests de API de cada recurso incluyen el caso de un billón.
* La nota de Fuzzing de Scorecard sigue en 0. Se acepta: lo que el fuzzing busca está cubierto, y se revisa si aparece un lector más complejo.
