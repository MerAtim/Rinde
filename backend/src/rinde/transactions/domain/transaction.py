"""El movimiento: cuánta plata entró o salió, de qué cuenta y cuándo (ADR-0011)."""

from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta
from enum import StrEnum
from typing import ClassVar
from uuid import UUID

from rinde.shared.domain.money import Currency, Money
from rinde.shared.domain.text import is_clean, normalize
from rinde.transactions.domain.category import Category, TransactionKind
from rinde.transactions.domain.errors import (
    CategoryKindMismatchError,
    InstallmentKindFixedError,
    TransactionAmountNotPositiveError,
    TransactionCurrencyMismatchError,
    TransactionDateInFutureError,
    TransactionDeletedError,
    TransactionDescriptionInvalidError,
)

# La fecha la elige la persona y su reloj puede ir adelantado del UTC del servidor.
# Un día de tolerancia evita rechazar un gasto de esta noche en Buenos Aires.
# Las transferencias usan la misma tolerancia: es la misma razón (ADR-0014).
FUTURE_TOLERANCE = timedelta(days=1)


class AuditAction(StrEnum):
    """Lo que le pasó a un movimiento, tal como queda en el log (ADR-0011)."""

    REGISTERED = "registered"
    EDITED = "edited"
    DELETED = "deleted"
    RESTORED = "restored"


@dataclass(frozen=True, slots=True)
class Description:
    """Texto libre y opcional: "asado con los del trabajo"."""

    MAX_LENGTH: ClassVar[int] = 120
    value: str

    @classmethod
    def parse(cls, raw: str | None) -> Description | None:
        if raw is None:
            return None
        value = normalize(raw)
        if not value:
            return None
        if len(value) > cls.MAX_LENGTH or not is_clean(value):
            raise TransactionDescriptionInvalidError
        return cls(value)


@dataclass(frozen=True, slots=True)
class TargetAccount:
    """Lo que movimientos necesita saber de una cuenta: cuál es, en qué moneda
    y si sigue activa."""

    id: UUID
    currency: Currency
    is_archived: bool = False


@dataclass(frozen=True, slots=True)
class Draft:
    """Lo que la persona carga. Registrar y editar validan lo mismo, acá."""

    kind: TransactionKind
    money: Money
    category: Category
    occurred_on: date
    description: Description | None = None

    def check(self, currency: Currency, at: datetime) -> None:
        if not self.money.is_positive:
            raise TransactionAmountNotPositiveError
        self.money.ensure_storable()
        if self.money.currency is not currency:
            raise TransactionCurrencyMismatchError
        if self.category.kind is not self.kind:
            raise CategoryKindMismatchError
        if self.occurred_on > (at + FUTURE_TOLERANCE).date():
            raise TransactionDateInFutureError


@dataclass(frozen=True, slots=True)
class InstallmentRef:
    """De qué plan es una cuota y cuál es: "cuota 3 de 6" (ADR-0026)."""

    plan_id: UUID
    number: int
    count: int


@dataclass(frozen=True, slots=True)
class RecurrenceRef:
    """De qué regla salió un movimiento recurrente y qué vez es (ADR-0027)."""

    rule_id: UUID
    number: int


@dataclass(frozen=True, slots=True)
class Transaction:
    id: UUID
    owner_id: UUID
    account_id: UUID
    kind: TransactionKind
    money: Money
    """Siempre positivo: el signo lo da `kind` (ADR-0011)."""
    category_id: UUID
    occurred_on: date
    """Fecha de valor: cuándo pasó, que no siempre es cuándo se anotó."""
    created_at: datetime
    updated_at: datetime
    description: Description | None = None
    deleted_at: datetime | None = None
    source_fingerprint: str | None = None
    """Solo en los importados: la huella de su línea en el archivo (ADR-0023).

    Editar el movimiento la conserva, así reimportar el mismo archivo no lo duplica.
    """
    installment: InstallmentRef | None = None
    """Solo en las cuotas. Editar la cuota la conserva: sigue siendo esa cuota."""
    recurrence: RecurrenceRef | None = None
    """Solo en los generados por una regla. Editarlo la conserva."""

    def __post_init__(self) -> None:
        # En todo movimiento, no solo al registrarlo: también en el que se lee de la base.
        if not self.money.is_positive:
            raise TransactionAmountNotPositiveError
        self.money.ensure_storable()

    @property
    def is_deleted(self) -> bool:
        return self.deleted_at is not None

    @property
    def signed_amount(self) -> Money:
        """Lo que le suma a la cuenta: negativo si es un gasto."""
        return self.money if self.kind is TransactionKind.INCOME else -self.money

    def edited(self, draft: Draft, at: datetime) -> Transaction:
        """Edita todo junto: las reglas cruzan los campos y se validan de una."""
        if self.is_deleted:
            raise TransactionDeletedError
        if self.installment is not None and draft.kind is not self.kind:
            raise InstallmentKindFixedError
        draft.check(self.money.currency, at)
        return replace(
            self,
            kind=draft.kind,
            money=draft.money,
            category_id=draft.category.id,
            occurred_on=draft.occurred_on,
            description=draft.description,
            updated_at=at,
        )

    def deleted(self, at: datetime) -> Transaction:
        """Idempotente: borrar dos veces conserva la primera fecha (ADR-0011)."""
        return self if self.is_deleted else replace(self, deleted_at=at, updated_at=at)

    def restored(self, at: datetime) -> Transaction:
        """Deshacer un borrado, mientras la persona sigue mirando la pantalla."""
        return self if not self.is_deleted else replace(self, deleted_at=None, updated_at=at)


def register(  # noqa: PLR0913  (todos por nombre: es el constructor del agregado)
    draft: Draft,
    account: TargetAccount,
    *,
    transaction_id: UUID,
    owner_id: UUID,
    at: datetime,
    source_fingerprint: str | None = None,
    installment: InstallmentRef | None = None,
    recurrence: RecurrenceRef | None = None,
) -> Transaction:
    """Crea un movimiento válido o no lo crea."""
    draft.check(account.currency, at)
    return Transaction(
        id=transaction_id,
        owner_id=owner_id,
        account_id=account.id,
        kind=draft.kind,
        money=draft.money,
        category_id=draft.category.id,
        occurred_on=draft.occurred_on,
        created_at=at,
        updated_at=at,
        description=draft.description,
        source_fingerprint=source_fingerprint,
        installment=installment,
        recurrence=recurrence,
    )
