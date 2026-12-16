from datetime import UTC, datetime
from urllib.parse import parse_qs, urlsplit

import pytest
from hypothesis import given
from hypothesis import strategies as st

from rinde.auth.domain.errors import TwoFactorCodeInvalidError
from rinde.auth.domain.totp import (
    encode_secret,
    hotp,
    matching_step,
    normalize_code,
    provisioning_uri,
    time_step,
)

# El secreto de los vectores de prueba de las dos RFC.
RFC_SECRET = b"12345678901234567890"


@pytest.mark.parametrize(
    ("counter", "expected"),
    list(
        enumerate(
            [
                "755224",
                "287082",
                "359152",
                "969429",
                "338314",
                "254676",
                "287922",
                "162583",
                "399871",
                "520489",
            ]
        )
    ),
)
def test_hotp_matches_the_rfc_4226_vectors(counter: int, expected: str) -> None:
    """RFC 4226, apéndice D."""
    assert hotp(RFC_SECRET, counter) == expected


@pytest.mark.parametrize(
    ("unix_time", "expected"),
    [
        # RFC 6238, apéndice B, con SHA-1. La RFC da 8 dígitos; con 6 son los
        # últimos 6, porque el código es el mismo número módulo 10^6.
        (59, "287082"),
        (1111111109, "081804"),
        (1111111111, "050471"),
        (1234567890, "005924"),
        (2000000000, "279037"),
        (20000000000, "353130"),
    ],
)
def test_totp_matches_the_rfc_6238_vectors(unix_time: int, expected: str) -> None:
    step = time_step(datetime.fromtimestamp(unix_time, tz=UTC))

    assert hotp(RFC_SECRET, step) == expected


def test_accepts_the_current_code_and_one_step_to_each_side() -> None:
    now = 1000

    for step in (999, 1000, 1001):
        assert (
            matching_step(RFC_SECRET, hotp(RFC_SECRET, step), now_step=now, last_used_step=None)
            == step
        )


@pytest.mark.parametrize("step", [998, 1002])
def test_rejects_codes_two_steps_away(step: int) -> None:
    with pytest.raises(TwoFactorCodeInvalidError):
        matching_step(RFC_SECRET, hotp(RFC_SECRET, step), now_step=1000, last_used_step=None)


def test_a_code_works_only_once() -> None:
    code = hotp(RFC_SECRET, 1000)
    used = matching_step(RFC_SECRET, code, now_step=1000, last_used_step=None)

    with pytest.raises(TwoFactorCodeInvalidError):
        matching_step(RFC_SECRET, code, now_step=1000, last_used_step=used)


def test_an_older_code_is_rejected_once_a_newer_one_was_used() -> None:
    with pytest.raises(TwoFactorCodeInvalidError):
        matching_step(RFC_SECRET, hotp(RFC_SECRET, 999), now_step=1000, last_used_step=1000)


def test_the_next_code_still_works_after_one_was_used() -> None:
    step = matching_step(RFC_SECRET, hotp(RFC_SECRET, 1001), now_step=1000, last_used_step=1000)

    assert step == 1001


@pytest.mark.parametrize("raw", ["123 456", "123-456", " 123456 "])
def test_codes_accept_spaces_and_dashes(raw: str) -> None:
    assert normalize_code(raw) == "123456"


@pytest.mark.parametrize("raw", ["", "12345", "1234567", "12345a", "١٢٣٤٥٦", "1" * 17])
def test_malformed_codes_are_rejected(raw: str) -> None:
    with pytest.raises(TwoFactorCodeInvalidError):
        normalize_code(raw)


@given(st.binary(min_size=20, max_size=20), st.integers(min_value=0, max_value=2**40))
def test_codes_are_always_six_digits(secret: bytes, counter: int) -> None:
    code = hotp(secret, counter)

    assert len(code) == 6
    assert code.isascii()
    assert code.isdigit()


def test_the_secret_is_shown_as_base32_without_padding() -> None:
    assert encode_secret(RFC_SECRET) == "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"


def test_the_qr_carries_the_issuer_the_account_and_the_parameters() -> None:
    uri = urlsplit(provisioning_uri(RFC_SECRET, "mechi.r"))

    assert uri.scheme == "otpauth"
    assert uri.netloc == "totp"
    assert uri.path == "/Rinde:mechi.r"
    assert parse_qs(uri.query) == {
        "secret": ["GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"],
        "issuer": ["Rinde"],
        "algorithm": ["SHA1"],
        "digits": ["6"],
        "period": ["30"],
    }
