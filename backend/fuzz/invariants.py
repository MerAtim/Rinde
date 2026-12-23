"""Lo que tiene que cumplir cualquier extracto leído, venga de donde venga (ADR-0049).

Lo comparten los arneses de fuzzing y es lo mismo que exigen los tests de
propiedades (ADR-0047): si el lector acepta una línea, esa línea se puede usar.
"""

from rinde.imports.domain.statement import DESCRIPTION_LENGTH, Statement


def check_statement(statement: Statement) -> None:
    for line in statement.lines:
        assert line.signed_amount.is_finite()
        assert line.signed_amount != 0
        assert line.number >= 1
        assert line.description is None or len(line.description) <= DESCRIPTION_LENGTH
