"""Códigos de un solo uso basados en el tiempo: TOTP, RFC 6238 sobre HOTP, RFC 4226 (ADR-0038).

Parámetros fijos: HMAC-SHA1, 6 dígitos y pasos de 30 segundos. Son los únicos
que entienden todas las apps de autenticación; Google Authenticator ignora
cualquier otro valor del QR. SHA-1 sigue siendo seguro dentro de un HMAC: lo
que está roto es su resistencia a colisiones, que el HMAC no usa (RFC 6238,
sección 5.1; NIST SP 800-107).

Solo usa la biblioteca estándar: el algoritmo entra en treinta líneas y los
tests lo verifican contra los vectores de los apéndices de las dos RFC.
"""

import base64
import hashlib
import hmac
import string
from datetime import datetime
from urllib.parse import quote, urlencode

from rinde.auth.domain.errors import TwoFactorCodeInvalidError

DIGITS = 6
STEP_SECONDS = 30
SECRET_BYTES = 20
"""160 bits: el largo que recomienda la RFC 4226 (sección 4) para el secreto."""
ISSUER = "Rinde"
# Cuántos pasos de diferencia se toleran hacia cada lado: un código recién
# vencido o el reloj del celular algo corrido. La RFC 6238 (sección 5.2)
# recomienda uno como máximo.
TOLERANCE_STEPS = 1
_MAX_CODE_LENGTH = 16
_DYNAMIC_TRUNCATION_MASK = 0x7FFFFFFF


def time_step(at: datetime) -> int:
    """El número de paso de 30 segundos desde la época Unix."""
    return int(at.timestamp()) // STEP_SECONDS


def hotp(secret: bytes, counter: int) -> str:
    """Un código HOTP (RFC 4226, sección 5.3)."""
    digest = hmac.digest(secret, counter.to_bytes(8, "big"), hashlib.sha1)
    offset = digest[-1] & 0x0F
    value = int.from_bytes(digest[offset : offset + 4], "big") & _DYNAMIC_TRUNCATION_MASK
    return str(value % 10**DIGITS).zfill(DIGITS)


def normalize_code(raw: str) -> str:
    """Acepta espacios y guiones, como cuando la app muestra "123 456"."""
    if len(raw) > _MAX_CODE_LENGTH:
        raise TwoFactorCodeInvalidError
    cleaned = raw.replace(" ", "").replace("-", "")
    if len(cleaned) != DIGITS or any(char not in string.digits for char in cleaned):
        raise TwoFactorCodeInvalidError
    return cleaned


def matching_step(secret: bytes, code: str, *, now_step: int, last_used_step: int | None) -> int:
    """El paso al que corresponde el código, si vale; si no, falla.

    Un código ya usado no vuelve a valer, ni ninguno anterior: NIST SP 800-63B-4
    (sección 3.1.4.2) exige que cada uno sirva una sola vez. Por eso se compara
    contra el último paso aceptado, y el más nuevo que coincide es el que cuenta.
    Se calculan siempre los tres candidatos y se comparan en tiempo constante:
    la respuesta no delata cuál estuvo cerca.
    """
    normalized = normalize_code(code)
    matched: int | None = None
    for step in range(now_step - TOLERANCE_STEPS, now_step + TOLERANCE_STEPS + 1):
        if hmac.compare_digest(hotp(secret, step), normalized):
            matched = step
    if matched is None or (last_used_step is not None and matched <= last_used_step):
        raise TwoFactorCodeInvalidError
    return matched


def encode_secret(secret: bytes) -> str:
    """Base32 sin relleno: lo que se tipea en la app si no se puede escanear el QR."""
    return base64.b32encode(secret).decode("ascii").rstrip("=")


def provisioning_uri(secret: bytes, account_name: str) -> str:
    """El contenido del QR, en el formato `otpauth://` que leen las apps.

    Se declaran los parámetros aunque sean los de siempre: así una app que los
    respeta no tiene que adivinar.
    """
    label = quote(f"{ISSUER}:{account_name}", safe=":")
    query = urlencode(
        {
            "secret": encode_secret(secret),
            "issuer": ISSUER,
            "algorithm": "SHA1",
            "digits": DIGITS,
            "period": STEP_SECONDS,
        }
    )
    return f"otpauth://totp/{label}?{query}"
