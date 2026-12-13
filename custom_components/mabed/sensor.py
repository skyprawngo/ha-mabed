from homeassistant.components.sensor import SensorEntity

from .entity import BedEntity


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([Angle(entry, 11, "Upper angle"), Angle(entry, 13, "Leg angle")])


class Angle(BedEntity, SensorEntity):
    _attr_native_unit_of_measurement = "°"

    @property
    def native_value(self):
        return self.bed.values.get(self.key)
