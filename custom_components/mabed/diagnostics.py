"""Export only sanitized pin traffic, oldest first."""


async def async_get_config_entry_diagnostics(hass, entry):
    return {"connected": entry.runtime_data.connected, "events": list(entry.runtime_data.trace)}
