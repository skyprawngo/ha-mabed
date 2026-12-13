from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity

from .entity import BedEntity


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([
        Connection(entry, "connection", "Connection"),
        Status(entry, 52, "Mood light"),
        Status(entry, 61, "Speaker"),
    ])


class Connection(BedEntity, BinarySensorEntity):
    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY

    @property
    def is_on(self):
        return self.bed.connected


class Status(BedEntity, BinarySensorEntity):
    @property
    def is_on(self):
        value = self.bed.values.get(self.key)
        return None if value is None else bool(value)
