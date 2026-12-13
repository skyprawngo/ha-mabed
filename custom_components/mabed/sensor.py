from homeassistant.components.sensor import SensorEntity

from .entity import BedEntity


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([
        Angle(entry, 11, "Upper angle"),
        Angle(entry, 13, "Leg angle"),
        PinSensor(entry, 14, "Table position"),
    ])


class PinSensor(BedEntity, SensorEntity):
    @property
    def native_value(self):
        return self.bed.values.get(self.key)


class Angle(PinSensor):
    _attr_native_unit_of_measurement = "°"
