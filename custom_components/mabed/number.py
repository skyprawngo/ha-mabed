"""Motor controls driven by feedback from the current bed connection."""
from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError

from .entity import BedEntity
from .server import LIMITS


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([
        Position(entry, 11, "Upper control", "mdi:bed"),
        Position(entry, 13, "Leg control", "mdi:angle-acute"),
        Position(entry, 14, "Table control", "mdi:table-furniture"),
    ])


class Position(BedEntity, NumberEntity):
    _attr_mode = NumberMode.SLIDER
    _attr_native_min_value = 0
    _attr_native_step = 1

    def __init__(self, entry, pin, name, icon):
        super().__init__(entry, f"control_{pin}", name)
        self.pin = pin
        self._attr_icon = icon
        self._attr_native_max_value = LIMITS[pin]
        self._attr_native_unit_of_measurement = None if pin == 14 else "°"

    @property
    def available(self):
        return self.bed.connected and self.pin in self.bed.values

    @property
    def native_value(self):
        return self.bed.targets.get(self.pin, self.bed.values.get(self.pin))

    @property
    def assumed_state(self):
        return self.bed.quality.get(self.pin) != "received"

    @property
    def extra_state_attributes(self):
        return self.bed.position_details(self.pin)

    async def async_set_native_value(self, value):
        try:
            await self.bed.set_position(self.pin, value)
        except ValueError as err:
            raise ServiceValidationError(str(err)) from err
        except OSError as err:
            raise HomeAssistantError("Ma Bed position command failed") from err
