import pytest

from rinde.auth.domain.errors import TwoFactorUnavailableError
from rinde.auth.infrastructure.secret_cipher import AesGcmSecretCipher, UnavailableSecretCipher

KEY = bytes(range(32))
SECRET = b"12345678901234567890"
OWNER = b"cuenta-uno"


def test_a_sealed_secret_opens_with_the_same_key_and_owner() -> None:
    cipher = AesGcmSecretCipher(KEY)

    sealed = cipher.seal(SECRET, context=OWNER)

    assert SECRET not in sealed
    assert cipher.open(sealed, context=OWNER) == SECRET


def test_each_seal_uses_a_fresh_nonce() -> None:
    cipher = AesGcmSecretCipher(KEY)

    assert cipher.seal(SECRET, context=OWNER) != cipher.seal(SECRET, context=OWNER)


def test_a_secret_copied_to_another_account_does_not_open() -> None:
    cipher = AesGcmSecretCipher(KEY)
    sealed = cipher.seal(SECRET, context=OWNER)

    with pytest.raises(TwoFactorUnavailableError):
        cipher.open(sealed, context=b"cuenta-dos")


def test_another_key_does_not_open_it() -> None:
    sealed = AesGcmSecretCipher(KEY).seal(SECRET, context=OWNER)

    with pytest.raises(TwoFactorUnavailableError):
        AesGcmSecretCipher(bytes(32)).open(sealed, context=OWNER)


def test_a_tampered_secret_does_not_open() -> None:
    cipher = AesGcmSecretCipher(KEY)
    sealed = bytearray(cipher.seal(SECRET, context=OWNER))
    sealed[-1] ^= 1

    with pytest.raises(TwoFactorUnavailableError):
        cipher.open(bytes(sealed), context=OWNER)


def test_an_unknown_format_version_does_not_open() -> None:
    cipher = AesGcmSecretCipher(KEY)
    sealed = cipher.seal(SECRET, context=OWNER)

    with pytest.raises(TwoFactorUnavailableError):
        cipher.open(b"\x02" + sealed[1:], context=OWNER)


@pytest.mark.parametrize("length", [16, 31, 33])
def test_only_256_bit_keys_are_accepted(length: int) -> None:
    with pytest.raises(ValueError, match="32 bytes"):
        AesGcmSecretCipher(bytes(length))


def test_without_a_key_nothing_is_sealed_or_opened() -> None:
    cipher = UnavailableSecretCipher()

    with pytest.raises(TwoFactorUnavailableError):
        cipher.seal(SECRET, context=OWNER)
    with pytest.raises(TwoFactorUnavailableError):
        cipher.open(SECRET, context=OWNER)
