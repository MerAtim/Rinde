"""Avisos de pip-audit contra una lista de excepciones con fecha de revisión.

Uso (desde backend/): uv run python ../scripts/pip-audit.py \
    audit-exceptions.json requisitos.txt

Es el par de scripts/npm-audit.mjs, con las mismas reglas. Cuando un aviso no
tiene versión corregida, la CI queda en rojo sin ninguna acción posible. Este
script acepta solo los avisos listados, cada uno con su motivo, y falla en
tres casos:
  * un aviso que no está en la lista;
  * una excepción cuya fecha de revisión ya pasó: hay que volver a mirarla;
  * una excepción que ya no aparece en el audit: hay que quitarla, para que
    la lista no crezca con excepciones muertas.

Se usa esto y no `pip-audit --ignore-vuln` porque esa opción ignora para
siempre: no vence ni avisa cuando la excepción sobra.

pip-audit no informa severidad, así que, a diferencia de npm, cuenta todo
aviso. Las excepciones se escriben con el identificador GHSA, que es el que
usa también el frontend; el aviso puede venir con otro (CVE, PYSEC) y el GHSA
entre sus alias.
"""

import json
import re
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, NoReturn

ID_PATTERN = re.compile(r"^GHSA(-[0-9a-z]{4}){3}$")
DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def fail(lines: list[str]) -> NoReturn:
    for line in lines:
        sys.stderr.write(f"{line}\n")
    sys.exit(1)


def load_exceptions(path: str) -> list[dict[str, str]]:
    exceptions: list[dict[str, str]] = json.loads(Path(path).read_text("utf-8"))
    problems = []
    for entry in exceptions:
        advisory_id = entry.get("id", "")
        if not ID_PATTERN.match(advisory_id):
            problems.append(f"Identificador inválido: {advisory_id}")
        if not entry.get("package") or not entry.get("reason"):
            problems.append(f"{advisory_id}: falta el paquete o el motivo.")
        if not DATE_PATTERN.match(entry.get("review_by", "")):
            problems.append(f"{advisory_id}: la fecha de revisión tiene que ser AAAA-MM-DD.")
    if problems:
        fail(problems)
    return exceptions


def run_audit(requirements: str) -> dict[str, Any]:
    # pip-audit sale con 1 si encuentra avisos: el resultado se lee del JSON.
    # El comando es fijo; lo único de afuera es la ruta que arma la CI.
    result = subprocess.run(  # noqa: S603
        [
            sys.executable,
            "-m",
            "pip_audit",
            "--strict",
            "--disable-pip",
            "--require-hashes",
            "--format",
            "json",
            "--requirement",
            requirements,
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    try:
        report: dict[str, Any] = json.loads(result.stdout)
    except json.JSONDecodeError:
        fail(["pip-audit no devolvió JSON:", result.stderr])
    return report


def advisories(report: dict[str, Any]) -> dict[str, str]:
    """Cada aviso encontrado, por su GHSA si lo tiene, con una descripción."""
    found = {}
    for dependency in report.get("dependencies", []):
        for vuln in dependency.get("vulns", []):
            ids = [vuln["id"], *vuln.get("aliases", [])]
            key = next((i for i in ids if ID_PATTERN.match(i)), vuln["id"])
            found[key] = f"{dependency['name']} {dependency['version']}, {key}"
    return found


def main() -> None:
    exceptions = load_exceptions(sys.argv[1])
    found = advisories(run_audit(sys.argv[2]))
    accepted = {entry["id"] for entry in exceptions}
    today = datetime.now(UTC).date().isoformat()
    problems = [
        f"Sin atender: {description}" for key, description in found.items() if key not in accepted
    ]
    for entry in exceptions:
        if entry["id"] not in found:
            problems.append(f"{entry['id']} ya no aparece en el audit: quitá la excepción.")
        elif entry["review_by"] < today:
            problems.append(f"{entry['id']} venció el {entry['review_by']}: revisala.")
        else:
            sys.stdout.write(
                f"Aceptado hasta el {entry['review_by']}: {entry['id']} en {entry['package']}.\n"
            )
    if problems:
        fail(problems)
    sys.stdout.write("Sin vulnerabilidades sin atender.\n")


if __name__ == "__main__":
    main()
