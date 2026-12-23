"""Fuzzing del lector del resumen PDF de Banco Macro con Atheris (ADR-0049).

Se prueba el dominio, que arma el extracto con las palabras y sus posiciones.
Sacar las palabras del PDF lo hace una biblioteca de terceros, en un proceso
aislado con tope de memoria, CPU y tiempo (ADR-0031): ese tramo no se fuzzea acá.

Arranca de las semillas de `fuzz/seeds/macro_pdf`, sacadas del resumen inventado
de los tests: sin ellas, el fuzzer tarda en armar un encabezado de tabla en su
lugar y casi no llega a los movimientos.

    python fuzz/fuzz_macro_pdf.py corpus fuzz/seeds/macro_pdf -max_total_time=60
"""

import math
import sys

import atheris

with atheris.instrument_imports():
    from invariants import check_statement

    from rinde.imports.domain.errors import StatementImportError
    from rinde.imports.domain.macro_pdf import MAX_PAGES, Word, read_macro

MAX_WORDS = 2_000
"""Un resumen de veinte páginas llenas no pasa de unas mil palabras."""


def pages_from(data: bytes) -> list[list[Word]]:
    """Las páginas, en texto para poder escribir semillas a mano.

    Un renglón por palabra: `arriba x0 x1 texto`, en puntos. Las páginas se
    separan con un salto de página. Los renglones mal formados se saltean, y
    también las coordenadas no finitas: las de un PDF son números reales.
    """
    text = data.decode("utf-8", errors="replace")
    pages: list[list[Word]] = []
    words = 0
    for raw_page in text.split("\f")[:MAX_PAGES]:
        page: list[Word] = []
        for line in raw_page.splitlines():
            parts = line.split(" ", 3)
            if len(parts) != 4 or words >= MAX_WORDS:  # noqa: PLR2004
                continue
            try:
                top, x0, x1 = (float(value) for value in parts[:3])
            except ValueError:
                continue
            if all(math.isfinite(value) for value in (top, x0, x1)):
                page.append(Word(parts[3], x0, x1, top))
                words += 1
        pages.append(page)
    return pages


def test_one_input(data: bytes) -> None:
    try:
        statement = read_macro(pages_from(data))
    except StatementImportError:
        return
    check_statement(statement)


def main() -> None:
    atheris.Setup(sys.argv, test_one_input)
    atheris.Fuzz()


if __name__ == "__main__":
    main()
