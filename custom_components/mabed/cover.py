"""Percentage controls for HomeKit Bridge."""
from homeassistant.components.cover import CoverEntity, CoverEntityFeature
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError

from .entity import BedEntity
from .server import LIMITS


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([
        BedCover(entry, 11, "Upper"),
        BedCover(entry, 13, "Leg"),
        BedCover(entry, 14, "Table"),
    ])


class BedCover(BedEntity, CoverEntity):
    _attr_supported_features = (
        CoverEntityFeature.OPEN | CoverEntityFeature.CLOSE
        | CoverEntityFeature.SET_POSITION | CoverEntityFeature.STOP
    )

    def __init__(self, entry, pin, name):
        super().__init__(entry, f"cover_{pin}", name)
        self.pin = pin

    @property
    def available(self):
        return self.bed.connected and self.pin in self.bed.values

    @property
    def current_cover_position(self):
        value = self.bed.values.get(self.pin)
        if value is None:
            return None
        return round(value * 100 / LIMITS[self.pin])

    @property
    def is_closed(self):
        position = self.current_cover_position
        return None if position is None else position == 0

    async def async_set_cover_position(self, **kwargs):
        percent = kwargs["position"]
        if not 0 <= percent <= 100:
            raise ServiceValidationError("Expected 0–100%")
        try:
            await self.bed.set_position(self.pin, (percent * LIMITS[self.pin] + 50) // 100)
        except OSError as err:
            raise HomeAssistantError("Ma Bed position command failed") from err

    async def async_open_cover(self, **kwargs):
        await self.async_set_cover_position(position=100)

    async def async_close_cover(self, **kwargs):
        await self.async_set_cover_position(position=0)

    async def async_stop_cover(self, **kwargs):
        # The controller has one shared stop for all three axes.
        try:
            await self.bed.stop_motion()
        except OSError as err:
            raise HomeAssistantError("Ma Bed stop failed") from err
