"""Base entity for InvertirOnline (IOL) integration."""

from __future__ import annotations

from collections.abc import Sequence

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import IOLDataUpdateCoordinator


def async_cleanup_orphaned_entities(
    hass: HomeAssistant,
    entry: ConfigEntry,
    platform_domain: str,
    entities: Sequence[IOLEntity],
) -> None:
    """Remove orphaned registry entries for this config entry and platform."""
    ent_reg = er.async_get(hass)
    active_uids = {entity.unique_id for entity in entities if entity.unique_id}
    for reg_entry in er.async_entries_for_config_entry(ent_reg, entry.entry_id):
        if reg_entry.domain == platform_domain and reg_entry.unique_id not in active_uids:
            ent_reg.async_remove(reg_entry.entity_id)


class IOLEntity(CoordinatorEntity[IOLDataUpdateCoordinator]):
    """Common base entity linked to the IOL brokerage account device."""

    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: IOLDataUpdateCoordinator,
        unique_id_suffix: str,
    ) -> None:
        """Initialize the base IOL entity."""
        super().__init__(coordinator)
        entry = coordinator.config_entry
        account_id = (
            entry.unique_id.removeprefix("iol_")
            if entry.unique_id
            else entry.entry_id
        )

        self._attr_unique_id = f"{account_id}_{unique_id_suffix}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, str(coordinator.config_entry.entry_id))},
            name=coordinator.config_entry.title,
            manufacturer="InvertirOnline (IOL)",
            model="Cuenta Comitente",
            entry_type=DeviceEntryType.SERVICE,
        )
