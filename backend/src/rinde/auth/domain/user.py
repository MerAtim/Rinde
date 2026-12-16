"""Cuenta de usuario. Solo guarda lo necesario para autenticar: ningún dato personal."""

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from rinde.auth.domain.username import Username


@dataclass(frozen=True, slots=True)
class User:
    id: UUID
    username: Username
    password_hash: str
    recovery_code_hash: str
    created_at: datetime
    demo_expires_at: datetime | None = None
    """Solo en una cuenta demo: cuándo vence y se borra (ADR-0028)."""
    totp_secret: bytes | None = None
    """Secreto de la verificación en dos pasos, cifrado; None si no está activa (ADR-0038)."""
    totp_pending_secret: bytes | None = None
    """Secreto cifrado de una activación empezada que todavía no se confirmó con un código."""
    totp_last_step: int | None = None
    """Último paso de 30 segundos aceptado: ese código y los anteriores ya no valen."""

    @property
    def is_demo(self) -> bool:
        return self.demo_expires_at is not None

    @property
    def two_factor_enabled(self) -> bool:
        return self.totp_secret is not None

    def is_expired(self, now: datetime) -> bool:
        return self.demo_expires_at is not None and self.demo_expires_at <= now
