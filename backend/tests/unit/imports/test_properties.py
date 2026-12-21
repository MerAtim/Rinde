"""Propiedades de la importación: lo que vale para cualquier archivo (ADR-0023, ADR-0047).

Los tests de ejemplo prueban los casos que se nos ocurren; estos le tiran a cada
lector lo que genere Hypothesis (bytes basura, celdas casi válidas, palabras de
PDF en cualquier lugar) y exigen una sola cosa: que la respuesta sea un extracto
o un error del dominio con su código. Cualquier otra excepción sería un 500.

Es la idea del fuzzing (enviar entradas al azar hasta que algo se rompa), dentro
de pytest y en cada corrida de la CI.
"""

import contextlib
from datetime import date
from decimal import Decimal
from uuid import uuid4

from hypothesis import given
from hypothesis import strategies as st

from rinde.imports.domain.batch import AccountState, classify, fingerprints
from rinde.imports.domain.csv_layout import (
    CsvLayout,
    DateOrder,
    DebitCredit,
    DecimalMark,
    Delimiter,
    Encoding,
    SignedAmount,
    parse_amount,
    parse_date,
)
from rinde.imports.domain.errors import StatementImportError
from rinde.imports.domain.macro_pdf import Word, read_macro
from rinde.imports.domain.statement import DESCRIPTION_LENGTH, ParsedLine, Statement
from rinde.shared.domain.money import Currency

LAYOUTS = st.builds(
    CsvLayout,
    delimiter=st.sampled_from(Delimiter),
    encoding=st.sampled_from(Encoding),
    decimal_mark=st.sampled_from(DecimalMark),
    date_order=st.sampled_from(DateOrder),
    has_header=st.booleans(),
    date_column=st.just(0),
    description_column=st.just(1),
    amount=st.sampled_from([SignedAmount(2), DebitCredit(2, 3)]),
)

# Lo que aparece en un extracto, más lo que lo rompe: comillas, separadores,
# saltos de línea, fórmulas, notación científica y dígitos de otro alfabeto.
CELLS = st.text(alphabet=st.sampled_from('0123456789.,-+()$ /;\t"\n=eE\u0661ñ'), max_size=16)


def _read(layout: CsvLayout, content: bytes) -> Statement | None:
    """El extracto, o `None` si el lector lo rechazó con un error del dominio."""
    try:
        return layout.read(content)
    except StatementImportError:
        return None


@given(LAYOUTS, st.binary(max_size=512))
def test_any_bytes_give_a_statement_or_a_domain_error(layout: CsvLayout, content: bytes) -> None:
    _read(layout, content)


@given(
    LAYOUTS,
    st.lists(st.lists(CELLS, max_size=5), max_size=10),
    st.sampled_from([";", ",", "\t"]),
)
def test_every_line_read_from_a_csv_is_usable(
    layout: CsvLayout, rows: list[list[str]], separator: str
) -> None:
    content = "\n".join(separator.join(row) for row in rows).encode()

    statement = _read(layout, content)

    for line in [] if statement is None else statement.lines:
        assert line.signed_amount.is_finite()
        assert line.signed_amount != 0
        assert line.number >= 1
        assert line.description is None or len(line.description) <= DESCRIPTION_LENGTH


@given(st.text(max_size=40), st.sampled_from(DecimalMark))
def test_any_text_is_an_amount_or_nothing(raw: str, mark: DecimalMark) -> None:
    value = parse_amount(raw, mark)

    assert value is None or value.is_finite()


@given(st.text(max_size=20), st.sampled_from(DateOrder))
def test_any_text_is_a_date_or_nothing(raw: str, order: DateOrder) -> None:
    assert parse_date(raw, order) is None or isinstance(parse_date(raw, order), date)


def _argentine(value: Decimal, style: str) -> str:
    """Como lo escribe un banco argentino: 1.234,56 con el signo en uno de sus lugares."""
    whole, _, cents = f"{abs(value):.2f}".partition(".")
    text = f"{int(whole):,}".replace(",", ".") + "," + cents
    if value >= 0:
        return text
    return {"leading": f"-{text}", "trailing": f"{text}-", "parentheses": f"({text})"}[style]


@given(
    st.decimals(min_value=-(10**15), max_value=10**15, places=2),
    st.sampled_from(["leading", "trailing", "parentheses"]),
)
def test_an_argentine_amount_is_read_exactly(value: Decimal, style: str) -> None:
    assert parse_amount(_argentine(value, style), DecimalMark.COMMA) == value


WORDS = st.builds(
    Word,
    text=st.sampled_from(
        [
            "FECHA",
            "DESCRIPCION",
            "REFERENCIA",
            "DEBITOS",
            "CREDITOS",
            "SALDO",
            "SALDO ULTIMO EXTRACTO",
            "FINAL",
            "INICIAL",
            "en",
            "pesos",
            "dolares",
            "01/10/26",
            "1.234,56",
            "1.234,56-",
            "0,00",
            "9" * 30 + ",00",
            "x",
        ]
    ),
    x0=st.floats(0, 600),
    x1=st.floats(0, 600),
    top=st.floats(0, 800),
)


@given(st.lists(st.lists(WORDS, max_size=40), max_size=3))
def test_any_page_layout_gives_a_statement_or_a_domain_error(pages: list[list[Word]]) -> None:
    with contextlib.suppress(StatementImportError):
        read_macro(pages)


@given(
    st.lists(st.decimals(allow_nan=False, allow_infinity=False).filter(bool), max_size=8),
    st.sampled_from(Currency),
)
def test_every_line_ends_up_in_the_batch_or_in_the_errors(
    amounts: list[Decimal], currency: Currency
) -> None:
    """Ningún monto, por enorme o diminuto, hace fallar la clasificación (ADR-0047)."""
    lines = [
        ParsedLine(number, date(2026, 11, 5), None, amount)
        for number, amount in enumerate(amounts, start=1)
    ]

    result = classify(
        Statement(lines, []),
        fingerprints(uuid4(), lines),
        AccountState(currency, set(), []),
        date(2026, 11, 10),
    )

    numbers = sorted([line.number for line in result.lines] + [e.number for e in result.errors])
    assert numbers == list(range(1, len(amounts) + 1))
