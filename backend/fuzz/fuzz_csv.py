"""Fuzzing del lector de CSV con Atheris (ADR-0049).

Atheris genera bytes guiado por la cobertura: guarda las entradas que recorren
código nuevo y las muta. Del primer byte sale la configuración del CSV
(separador, codificación, marca decimal...) y el resto es el archivo. Arranca
de las semillas de `fuzz/seeds/csv`: sin ellas tarda en dar con una fecha
válida, porque las expresiones regulares corren en C y no le dan pistas.

Solo se aceptan dos respuestas: un extracto que cumple las invariantes o un
error del dominio con su código. Cualquier otra excepción sería un 500.

    python fuzz/fuzz_csv.py corpus fuzz/seeds/csv -max_total_time=60
"""

import sys

import atheris

with atheris.instrument_imports():
    from invariants import check_statement

    from rinde.imports.domain.csv_layout import (
        CsvLayout,
        DateOrder,
        DebitCredit,
        DecimalMark,
        Delimiter,
        Encoding,
        SignedAmount,
    )
    from rinde.imports.domain.errors import StatementImportError


def layout_from(config: int) -> CsvLayout:
    """La configuración sale de los bits de un byte, para poder escribir semillas a mano.

    Bits 0 y 1: separador. 2: codificación. 3: marca decimal. 4: orden de la fecha.
    5: encabezado. 6: monto en una columna o en débito y crédito.
    """
    delimiters = list(Delimiter)
    return CsvLayout(
        delimiter=delimiters[(config & 0b11) % len(delimiters)],
        encoding=list(Encoding)[config >> 2 & 1],
        decimal_mark=list(DecimalMark)[config >> 3 & 1],
        date_order=list(DateOrder)[config >> 4 & 1],
        has_header=bool(config >> 5 & 1),
        date_column=0,
        description_column=1,
        amount=DebitCredit(2, 3) if config >> 6 & 1 else SignedAmount(2),
    )


def test_one_input(data: bytes) -> None:
    if not data:
        return
    layout = layout_from(data[0])
    try:
        statement = layout.read(data[1:])
    except StatementImportError:
        return
    check_statement(statement)


def main() -> None:
    atheris.Setup(sys.argv, test_one_input)
    atheris.Fuzz()


if __name__ == "__main__":
    main()
