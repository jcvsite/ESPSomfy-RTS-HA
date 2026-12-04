"""Support for ESPSomfy RTS updates."""

from __future__ import annotations

from typing import Any

from homeassistant.components.update import (
    UpdateDeviceClass,
    UpdateEntity,
    UpdateEntityFeature,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import EVT_CONNECTED, EVT_FWSTATUS, EVT_UPDPROGRESS
from .controller import ESPSomfyController
from .entity import ESPSomfyEntity


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up ESPSomfy RTS update based on a config entry."""
    controller: ESPSomfyController = config_entry.runtime_data
    data = controller.api.get_config()
    if "serverId" in data:
        async_add_entities([ESPSomfyRTSUpdateEntity(controller)])


class ESPSomfyRTSUpdateEntity(ESPSomfyEntity, UpdateEntity):
    """Defines an ESPSomfy RTS update entity."""

    _attr_device_class = UpdateDeviceClass.FIRMWARE
    _attr_supported_features = (
        UpdateEntityFeature.SPECIFIC_VERSION
        | UpdateEntityFeature.INSTALL
        | UpdateEntityFeature.PROGRESS
    )
    _attr_title = "ESPSomfy RTS Firmware"

    def __init__(self, controller: ESPSomfyController) -> None:
        """Initialize the update entity."""
        self._controller = controller
        self._available = True
        self._attr_name = "Firmware Update"
        self._attr_unique_id = f"update_{controller.unique_id}"
        self._update_status = 0
        self._fw_progress = 100
        self._app_progress = 100
        self._total_progress = 100
        if controller.check_for_update:
            self._attr_supported_features = (
                UpdateEntityFeature.INSTALL
                | UpdateEntityFeature.SPECIFIC_VERSION
                | UpdateEntityFeature.PROGRESS
                | UpdateEntityFeature.BACKUP
            )

        super().__init__(controller=controller, data=None)

    def _handle_coordinator_update(self) -> None:
        """Handle updated data from the coordinator."""
        if (
            self._controller.data["event"] == EVT_CONNECTED
            and "connected" in self._controller.data
        ):
            self._available = bool(self._controller.data["connected"])
            self.async_write_ha_state()
        elif self._controller.data["event"] == EVT_FWSTATUS:
            if (
                self._controller.check_for_update
                and self._controller.internet_available
            ):
                self._attr_supported_features = (
                    UpdateEntityFeature.INSTALL
                    | UpdateEntityFeature.SPECIFIC_VERSION
                    | UpdateEntityFeature.PROGRESS
                    | UpdateEntityFeature.BACKUP
                )
            else:
                self._attr_supported_features = (
                    UpdateEntityFeature.SPECIFIC_VERSION | UpdateEntityFeature.PROGRESS
                )
            self.async_write_ha_state()
        elif self.controller.data["event"] == EVT_UPDPROGRESS:
            d = self.controller.data
            if "part" in d:
                # A device payload with total 0 or missing fields must not
                # crash the update entity.
                try:
                    loaded, total = int(d.get("loaded", 0)), int(d.get("total", 0))
                except (TypeError, ValueError):
                    loaded, total = 0, 0
                pct = (loaded / total) * 100 if total > 0 else 0
                if int(d["part"]) == 0:
                    self._app_progress = 0
                    self._fw_progress = pct
                elif int(d["part"]) == 100:
                    self._fw_progress = 100
                    self._app_progress = pct
                self._total_progress = int((self._fw_progress + self._app_progress) / 2)
                self.async_write_ha_state()

    @property
    def available(self) -> bool:
        """Indicates whether the shade is available."""
        return self._available

    @property
    def can_install(self) -> bool:
        """Indicates whether the current version supports firmware installation."""
        return bool(self._controller.can_update)

    @property
    def installed_version(self) -> str | None:
        """Version currently installed and in use."""
        if (version := self.coordinator.version) is None:
            return None
        return str(version)

    @property
    def latest_version(self) -> str | None:
        """Latest version available for install."""
        if self.coordinator.check_for_update is False:
            return None
        if (latest := self.coordinator.latest_version) is None:
            return None
        return str(latest)

    @property
    def in_progress(self) -> bool | int | None:
        """Update installation progress."""
        if self._total_progress < 100:
            return self._total_progress
        return False

    @property
    def release_url(self) -> str | None:
        """URL to the full release notes of the latest version available."""
        if (version := self.latest_version) is None:
            return None
        return f"https://github.com/jcvsite/ESPSomfy-RTS/releases/tag/{version}"

    async def async_install(
        self, version: str | None, backup: bool, **kwargs: Any
    ) -> None:
        """Install an update."""
        # Report failures in the UI instead of returning silently.
        if backup and not await self._controller.create_backup():
            raise HomeAssistantError(
                "ESPSomfy RTS backup failed; firmware update not started"
            )
        target = version or self.latest_version
        if not target:
            raise HomeAssistantError("No ESPSomfy RTS firmware version to install")
        if not await self.controller.update_firmware(target):
            raise HomeAssistantError(
                f"ESPSomfy RTS did not accept the firmware update to {target}"
            )
