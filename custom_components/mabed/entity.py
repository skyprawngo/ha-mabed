from homeassistant.helpers.entity import Entity

from . import DOMAIN


class BedEntity(Entity):
    _attr_should_poll = False
    _attr_has_entity_name = True

    def __init__(self, entry, key, name):
        self.bed = entry.runtime_data
        self.key = key
        self._attr_name = name
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_device_info = {
            "identifiers": {(DOMAIN, entry.entry_id)},
            "name": entry.title,
            "manufacturer": "Birkits",
            "model": "Ma Bed 2",
        }

    @property
    def available(self):
        return self.key == "connection" or self.bed.connected

    async def async_added_to_hass(self):
        self.bed.listeners.add(self.async_write_ha_state)
        self.async_on_remove(lambda: self.bed.listeners.discard(self.async_write_ha_state))
