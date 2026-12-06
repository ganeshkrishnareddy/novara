import base64
import os

import pytest

from novara_core.modules.document_security import (
    DEV_KEY_ID,
    KEY_ENV,
    active_key_id,
    decrypt_secret,
    encrypt_secret,
    load_encryption_keys,
)


def _b64_key(byte_val: int) -> str:
    return base64.b64encode(bytes([byte_val]) * 32).decode("ascii")


def test_production_missing_key_fails_closed(monkeypatch):
    monkeypatch.delenv(KEY_ENV, raising=False)
    monkeypatch.delenv("NOVARA_DEV_MODE", raising=False)

    with pytest.raises(ValueError, match="NOVARA_DOCUMENT_ENCRYPTION_KEYS"):
        load_encryption_keys()

    monkeypatch.setenv("NOVARA_DEV_MODE", "false")
    with pytest.raises(ValueError, match="NOVARA_DOCUMENT_ENCRYPTION_KEYS"):
        encrypt_secret("top-secret")


def test_development_missing_key_uses_dev_fallback(monkeypatch):
    monkeypatch.delenv(KEY_ENV, raising=False)
    monkeypatch.setenv("NOVARA_DEV_MODE", "true")

    keys, active = load_encryption_keys()
    assert active == DEV_KEY_ID
    assert DEV_KEY_ID in keys
    assert len(keys[DEV_KEY_ID]) == 32

    token = encrypt_secret("dev-secret")
    assert token.startswith(f"v1.{DEV_KEY_ID}.")
    assert decrypt_secret(token) == "dev-secret"


def test_valid_configured_key(monkeypatch):
    k1 = _b64_key(1)
    monkeypatch.delenv("NOVARA_DEV_MODE", raising=False)
    monkeypatch.setenv(KEY_ENV, f"k1:{k1}")

    keys, active = load_encryption_keys()
    assert active == "k1"
    assert list(keys.keys()) == ["k1"]
    assert active_key_id() == "k1"

    token = encrypt_secret("hello-world")
    assert token.startswith("v1.k1.")
    assert decrypt_secret(token) == "hello-world"


def test_invalid_keys_rejected_without_leaking_secrets(monkeypatch):
    monkeypatch.delenv("NOVARA_DEV_MODE", raising=False)
    secret_b64 = _b64_key(7)
    short_b64 = base64.b64encode(b"too-short").decode("ascii")

    invalid_configs = [
        "bad-entry-without-colon",
        f"bad id!:{secret_b64}",
        "k1:not-valid-base64!!!",
        f"k1:{short_b64}",
        f"k1:{secret_b64},k1:{_b64_key(8)}:active",
        f"k1:{secret_b64}:active,k2:{_b64_key(8)}:active",
        f"k1:{secret_b64},k2:{_b64_key(8)}",
    ]

    for cfg in invalid_configs:
        monkeypatch.setenv(KEY_ENV, cfg)
        with pytest.raises(ValueError) as exc_info:
            load_encryption_keys()
        assert secret_b64 not in str(exc_info.value)


def test_multiple_key_identifiers(monkeypatch):
    k1 = _b64_key(11)
    k2 = _b64_key(22)
    monkeypatch.delenv("NOVARA_DEV_MODE", raising=False)
    monkeypatch.setenv(KEY_ENV, f"k1:{k1},k2:{k2}:active")

    keys, active = load_encryption_keys()
    assert active == "k2"
    assert set(keys.keys()) == {"k1", "k2"}
    assert active_key_id() == "k2"


def test_existing_encrypted_data_compatibility(monkeypatch):
    k1 = _b64_key(33)
    k2 = _b64_key(44)
    monkeypatch.delenv("NOVARA_DEV_MODE", raising=False)

    monkeypatch.setenv(KEY_ENV, f"k1:{k1}")
    legacy_token = encrypt_secret("legacy-document-secret")
    assert legacy_token.startswith("v1.k1.")

    monkeypatch.setenv(KEY_ENV, f"k1:{k1},k2:{k2}:active")
    assert decrypt_secret(legacy_token) == "legacy-document-secret"


def test_key_rotation(monkeypatch):
    k1 = _b64_key(55)
    k2 = _b64_key(66)
    monkeypatch.delenv("NOVARA_DEV_MODE", raising=False)

    monkeypatch.setenv(KEY_ENV, f"k1:{k1}")
    old_token = encrypt_secret("rotate-me")
    assert old_token.startswith("v1.k1.")

    monkeypatch.setenv(KEY_ENV, f"k1:{k1},k2:{k2}:active")
    plaintext = decrypt_secret(old_token)
    assert plaintext == "rotate-me"

    rotated_token = encrypt_secret(plaintext)
    assert rotated_token.startswith("v1.k2.")
    assert decrypt_secret(rotated_token) == "rotate-me"
