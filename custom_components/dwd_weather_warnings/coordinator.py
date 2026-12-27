# Modified for the independent CAP transport beta, 2026-12-27.
"""Local fork: use official CAP STATUS for explicitly selected fixed regions."""

from typing import override

from dwdwfsapi import DwdWeatherWarningsAPI

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryNotReady
from homeassistant.helpers.update_coordinator import (
    DataUpdateCoordinator, UpdateFailed, UpdateFailedUnreachable,
)
from homeassistant.util import location as location_util

from .cap_source import CapSource, is_commune
from .const import (
    CONF_REGION_DEVICE_TRACKER,
    CONF_REGION_IDENTIFIER,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    LOGGER,
)
from .exceptions import CoordinatesNotFoundError, EntityNotFoundError
from .util import get_position_data

type DwdWeatherWarningsConfigEntry = ConfigEntry[DwdWeatherWarningsCoordinator]


class DwdWeatherWarningsCoordinator(DataUpdateCoordinator[None]):
    """Custom coordinator for the dwd_weather_warnings integration."""

    config_entry: DwdWeatherWarningsConfigEntry
    api: DwdWeatherWarningsAPI | CapSource

    def __init__(
        self, hass: HomeAssistant, config_entry: DwdWeatherWarningsConfigEntry
    ) -> None:
        """Initialize the dwd_weather_warnings coordinator."""
        super().__init__(
            hass,
            LOGGER,
            config_entry=config_entry,
            name=DOMAIN,
            update_interval=DEFAULT_SCAN_INTERVAL,
        )

        self._device_tracker = None
        self._previous_position = None

    @override
    async def _async_setup(self) -> None:
        """Set up coordinator."""
        if region_identifier := self.config_entry.data.get(CONF_REGION_IDENTIFIER):
            if is_commune(str(region_identifier)):
                self.api = CapSource(str(region_identifier))
                return
            self.api = await self.hass.async_add_executor_job(
                DwdWeatherWarningsAPI, region_identifier
            )
            if not self.api.data_valid:
                raise ConfigEntryNotReady("DWD warning data could not be retrieved")
        else:
            self._device_tracker = self.config_entry.data.get(
                CONF_REGION_DEVICE_TRACKER
            )

    @override
    async def _async_update_data(self) -> None:
        """Get the latest data from the DWD Weather Warnings API."""
        if self._device_tracker is None and isinstance(self.api, CapSource):
            result = await self.hass.async_add_executor_job(self.api.poll)
            self.api.apply(result)
            self.update_interval = self.api.interval
            if not self.api.data_valid:
                raise UpdateFailedUnreachable(
                    f"DWD CAP {self.api.quality}: {self.api.error}"
                )
            return
        if self._device_tracker:
            try:
                position = get_position_data(self.hass, self._device_tracker)
            except (EntityNotFoundError, CoordinatesNotFoundError) as err:
                raise UpdateFailed(
                    translation_domain=DOMAIN,
                    translation_key="position_error",
                    translation_placeholders={"entity_id": self._device_tracker},
                ) from err

            distance = None
            if self._previous_position is not None:
                distance = location_util.distance(
                    self._previous_position[0],
                    self._previous_position[1],
                    position[0],
                    position[1],
                )

            if distance is None or distance > 50:
                # Only create a new object on the first update
                # or when the distance to the previous position
                # changes by more than 50 meters (to take GPS
                # inaccuracy into account).
                self.api = await self.hass.async_add_executor_job(
                    DwdWeatherWarningsAPI, position
                )
            else:
                # Otherwise update the API to check for new warnings.
                await self.hass.async_add_executor_job(self.api.update)

            self._previous_position = position
        else:
            await self.hass.async_add_executor_job(self.api.update)

        if not self.api.data_valid:
            raise UpdateFailed("DWD warning data could not be retrieved")
