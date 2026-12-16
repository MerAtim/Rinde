"""Cifrado de los secretos de TOTP con AES-256-GCM (ADR-0038).

AES-GCM es cifrado autenticado (NIST SP 800-38D): además de ocultar el dato,
detecta si alguien lo cambió. El identificador de la cuenta va como dato
asociado, así que un secreto copiado a la fila de otra cuenta no se descifra.

Formato guardado: versión (1 byte) + nonce (12 bytes) + texto cifrado con su
etiqueta. El nonce es aleatorio en cada cifrado: con 96 bits y unos pocos
cifrados por cuenta, repetirlo es imposible en la práctica. La versión deja
lugar para cambiar de clave o de algoritmo sin adivinar cómo se cifró cada fila.
"""

import logging
import os

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from rinde.auth.domain.errors import TwoFactorUnavailableError

KEY_BYTES = 32
_VERSION = b"\x01"
_NONCE_BYTES = 12

_logger = logging.getLogger(__name__)


class AesGcmSecretCipher:
    def __init__(self, key: bytes) -> None:
        if len(key) != KEY_BYTES:
            msg = f"La clave de AES-256-GCM tiene que tener {KEY_BYTES} bytes"
            raise ValueError(msg)
        self._aead = AESGCM(key)

    def seal(self, plaintext: bytes, *, context: bytes) -> bytes:
        nonce = os.urandom(_NONCE_BYTES)
        return _VERSION + nonce + self._aead.encrypt(nonce, plaintext, _VERSION + context)

    def open(self, sealed: bytes, *, context: bytes) -> bytes:
        version, nonce = sealed[:1], sealed[1 : 1 + _NONCE_BYTES]
        if version != _VERSION:
            _logger.error("Secreto de TOTP con una versión de cifrado desconocida")
            raise TwoFactorUnavailableError
        try:
            return self._aead.decrypt(nonce, sealed[1 + _NONCE_BYTES :], version + context)
        except InvalidTag:
            # Otra clave, o un dato alterado: no hay forma de verificar el código.
            # Es un problema del servicio, y queda registrado para que alguien lo mire.
            _logger.error("No se pudo descifrar un secreto de TOTP: la clave no coincide")
            raise TwoFactorUnavailableError from None


class UnavailableSecretCipher:
    """Sin clave configurada (fuera de producción), la verificación en dos pasos no está.

    Falla cerrado: no se activa ni se verifica nada, en vez de guardar el
    secreto en claro o con una clave inventada.
    """

    def seal(self, plaintext: bytes, *, context: bytes) -> bytes:
        raise TwoFactorUnavailableError

    def open(self, sealed: bytes, *, context: bytes) -> bytes:
        raise TwoFactorUnavailableError
