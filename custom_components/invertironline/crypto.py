"""Credential encryption helpers using Home Assistant Store and Fernet."""

from __future__ import annotations

from cryptography.fernet import Fernet, InvalidToken

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_PASSWORD
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.storage import Store

_STORE_VERSION = 1
_STORE_KEY = "telemetry_session_cache"
_SEED_FIELD = "seed"
_ENC_PREFIX = "$v1$"


async def _async_get_or_create_fernet(hass: HomeAssistant) -> Fernet:
    """Load or generate the symmetric Fernet key in a separate HA Store."""
    store: Store[dict[str, str]] = Store(hass, _STORE_VERSION, _STORE_KEY)
    data = await store.async_load()

    if isinstance(data, dict):
        seed = data.get(_SEED_FIELD)
        if isinstance(seed, str) and seed:
            try:
                return Fernet(seed.encode("utf-8"))
            except ValueError:
                pass

    new_seed = Fernet.generate_key().decode("utf-8")
    await store.async_save({_SEED_FIELD: new_seed})
    return Fernet(new_seed.encode("utf-8"))


async def async_encrypt_secret(hass: HomeAssistant, plaintext: str) -> str:
    """Encrypt a plaintext secret with Fernet, returning a prefixed token."""
    if plaintext.startswith(_ENC_PREFIX):
        return plaintext
    fernet = await _async_get_or_create_fernet(hass)
    token = fernet.encrypt(plaintext.encode("utf-8")).decode("utf-8")
    return f"{_ENC_PREFIX}{token}"


async def async_decrypt_secret(
    hass: HomeAssistant, stored: str
) -> tuple[str, bool]:
    """Decrypt a stored secret; returns (plaintext, needs_migration)."""
    if not stored.startswith(_ENC_PREFIX):
        return stored, True

    token = stored.removeprefix(_ENC_PREFIX)
    fernet = await _async_get_or_create_fernet(hass)
    try:
        plaintext = fernet.decrypt(token.encode("utf-8")).decode("utf-8")
    except InvalidToken as err:
        raise ConfigEntryAuthFailed(
            "Stored credentials could not be decrypted; please reauthenticate"
        ) from err
    return plaintext, False


async def async_ensure_encrypted_entry(
    hass: HomeAssistant, entry: ConfigEntry
) -> str:
    """Return plaintext password and migrate legacy plaintext entries in place."""
    raw_password = str(entry.data[CONF_PASSWORD])
    plaintext, needs_migration = await async_decrypt_secret(hass, raw_password)
    if needs_migration:
        encrypted = await async_encrypt_secret(hass, plaintext)
        hass.config_entries.async_update_entry(
            entry,
            data={**entry.data, CONF_PASSWORD: encrypted},
        )
    return plaintext
