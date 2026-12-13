from homeassistant.components.sensor import SensorEntity

from homeassistant.const import EntityCategory

from .entity import BedEntity


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([
        Angle(entry, 11, "Upper angle"),
        Angle(entry, 13, "Leg angle"),
        PinSensor(entry, 14, "Table position"),
        PinTrace(entry, "pin_trace", "Pin trace"),
    ])


class PinSensor(BedEntity, SensorEntity):
    @property
    def native_value(self):
        return self.bed.position(self.key)

    @property
    def extra_state_attributes(self):
        return self.bed.position_details(self.key)


class Angle(PinSensor):
    _attr_native_unit_of_measurement = "°"


class PinTrace(BedEntity, SensorEntity):
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_icon = "mdi:timeline-text"
    _unrecorded_attributes = frozenset({"recent_events"})

    @property
    def native_value(self):
        return self.bed.last_rx

    @property
    def extra_state_attributes(self):
        return {"recent_events": [line[:200] for line in list(self.bed.trace)[-60:][::-1]]}

    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        self.bed.trace_listeners.add(self.async_write_ha_state)
        self.async_on_remove(lambda: self.bed.trace_listeners.discard(self.async_write_ha_state))
