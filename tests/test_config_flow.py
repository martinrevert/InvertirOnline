"""Tests for InvertirOnline (IOL) config flow and options flow."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

from homeassistant import config_entries
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType

from custom_components.invertironline.api import IOLAuthError
from custom_components.invertironline.const import (
    CONF_EXTRA_TICKERS,
    CONF_SCAN_INTERVAL,
    DOMAIN,
)


async def test_config_flow_success(hass: HomeAssistant) -> None:
    """Test successful config flow with mocked IOL authentication."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"

    with (
        patch(
            "custom_components.invertironline.config_flow._validate_credentials",
            new=AsyncMock(return_value="987654"),
        ),
        patch(
            "custom_components.invertironline.async_setup_entry",
            return_value=True,
        ),
    ):
        result2 = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_USERNAME: "usuario_iol", CONF_PASSWORD: "secret_password"},
        )

    assert result2["type"] is FlowResultType.CREATE_ENTRY
    assert result2["title"] == "InvertirOnline (987654)"
    assert result2["data"][CONF_USERNAME] == "usuario_iol"
    stored_pw = result2["data"][CONF_PASSWORD]
    assert stored_pw != "secret_password"
    assert stored_pw.startswith("$v1$")

    from custom_components.invertironline.crypto import async_decrypt_secret

    decrypted, needs_migration = await async_decrypt_secret(hass, stored_pw)
    assert decrypted == "secret_password"
    assert needs_migration is False


async def test_config_flow_invalid_auth(hass: HomeAssistant) -> None:
    """Test config flow shows invalid_auth on HTTP 400/401."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )

    with patch(
        "custom_components.invertironline.config_flow._validate_credentials",
        new=AsyncMock(side_effect=IOLAuthError("HTTP 401")),
    ):
        result2 = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_USERNAME: "usuario_iol", CONF_PASSWORD: "wrong_password"},
        )

    assert result2["type"] is FlowResultType.FORM
    assert result2["errors"] == {"base": "invalid_auth"}


async def test_options_flow_extra_tickers(hass: HomeAssistant, mock_iol_api) -> None:
    """Test configuring additional tickers and polling interval via OptionsFlow."""
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    entry = MockConfigEntry(
        domain=DOMAIN,
        title="InvertirOnline (987654)",
        data={CONF_USERNAME: "usuario_iol", CONF_PASSWORD: "secret_password"},
        unique_id="iol_987654",
    )
    entry.add_to_hass(hass)

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "init"

    result2 = await hass.config_entries.options.async_configure(
        result["flow_id"],
        user_input={
            CONF_EXTRA_TICKERS: "GGAL, AL30, NYSE:AAPL",
            CONF_SCAN_INTERVAL: 20,
        },
    )

    assert result2["type"] is FlowResultType.CREATE_ENTRY
    assert result2["data"] == {
        CONF_EXTRA_TICKERS: ["GGAL", "AL30", "NYSE:AAPL"],
        CONF_SCAN_INTERVAL: 20,
    }
    await hass.async_block_till_done()


async def test_legacy_plaintext_password_migrated_on_setup(
    hass: HomeAssistant, mock_iol_api
) -> None:
    """Test legacy plaintext passwords in ConfigEntry are encrypted on setup."""
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.invertironline.crypto import async_decrypt_secret

    entry = MockConfigEntry(
        domain=DOMAIN,
        title="InvertirOnline (987654)",
        data={CONF_USERNAME: "usuario_iol", CONF_PASSWORD: "legacy_plaintext_pw"},
        unique_id="iol_987654",
    )
    entry.add_to_hass(hass)

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert entry.data[CONF_PASSWORD].startswith("$v1$")
    assert entry.data[CONF_PASSWORD] != "legacy_plaintext_pw"
    decrypted, needs_migration = await async_decrypt_secret(
        hass, entry.data[CONF_PASSWORD]
    )
    assert decrypted == "legacy_plaintext_pw"
    assert needs_migration is False


async def test_corrupted_encrypted_password_triggers_reauth(
    hass: HomeAssistant,
) -> None:
    """Test invalid Fernet token triggers ConfigEntryAuthFailed (reauth)."""
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    entry = MockConfigEntry(
        domain=DOMAIN,
        title="InvertirOnline (987654)",
        data={CONF_USERNAME: "usuario_iol", CONF_PASSWORD: "$v1$not-a-valid-fernet-token"},
        unique_id="iol_987654",
    )
    entry.add_to_hass(hass)

    assert not await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is config_entries.ConfigEntryState.SETUP_ERROR
