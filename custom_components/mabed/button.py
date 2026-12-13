from homeassistant.components.button import ButtonEntity
from homeassistant.exceptions import HomeAssistantError

from .entity import BedEntity


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([
        Stop(entry, "stop", "Stop"),
        Refresh(entry, "refresh_positions", "Refresh positions"),
    ])


class Refresh(BedEntity, ButtonEntity):
    _attr_icon = "mdi:refresh"

    async def async_press(self):
        try:
            await self.bed.request_positions()
        except OSError as err:
            raise HomeAssistantError("Could not query Ma Bed positions") from err


class Stop(BedEntity, ButtonEntity):
    _attr_icon = "mdi:stop"

    async def async_press(self):
        try:
            await self.bed.stop_motion()
        except OSError as err:
            raise HomeAssistantError("Could not send stop to Ma Bed") from err
