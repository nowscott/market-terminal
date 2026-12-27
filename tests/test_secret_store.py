from __future__ import annotations

import pytest

from backend.secret_store import (
    SECRET_PREFIX,
    SecretProtectionError,
    is_protected_secret,
    is_secret_protection_available,
    unprotect_secret,
)
from backend.services.ai import load_ai_settings, migrate_ai_key_store, save_ai_settings
from backend.store import Store


def test_saved_key_is_not_plaintext_when_dpapi_available(tmp_path) -> None:
    store = Store(tmp_path / "encrypted_ai.db")
    try:
        save_ai_settings(
            store,
            {"mode": "api", "base_url": "https://api.example.com/v1", "model": "demo-model",
             "api_key": "sk-dpapi-test-123456"},
        )
        raw = store.setting_get("ai")["api_key"]
        assert load_ai_settings(store)["api_key"] == "sk-dpapi-test-123456"
        if is_secret_protection_available():
            assert is_protected_secret(raw)
            assert "sk-dpapi-test-123456" not in raw
            assert unprotect_secret(raw) == "sk-dpapi-test-123456"
        else:
            assert raw == "sk-dpapi-test-123456"
    finally:
        store.close()


def test_legacy_plaintext_key_is_migrated(tmp_path) -> None:
    if not is_secret_protection_available():
        pytest.skip("DPAPI is Windows-only")
    store = Store(tmp_path / "legacy_ai.db")
    try:
        store.setting_set(
            "ai",
            {"mode": "api", "base_url": "https://api.example.com/v1", "model": "demo-model",
             "api_key": "sk-legacy-test-123456"},
        )
        assert migrate_ai_key_store(store) is True
        raw = store.setting_get("ai")["api_key"]
        assert is_protected_secret(raw)
        assert "sk-legacy-test-123456" not in raw
        assert migrate_ai_key_store(store) is False
        assert load_ai_settings(store)["api_key"] == "sk-legacy-test-123456"
    finally:
        store.close()


def test_invalid_protected_key_is_rejected() -> None:
    with pytest.raises(SecretProtectionError):
        unprotect_secret(SECRET_PREFIX + "not-valid-base64")
