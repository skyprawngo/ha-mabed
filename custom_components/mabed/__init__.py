"""Ma Bed integration."""
from .server import BedServer

DOMAIN = "mabed"
PLATFORMS = ["binary_sensor", "sensor", "button", "number", "cover"]


async def async_setup_entry(hass, entry):
    from homeassistant.const import EVENT_HOMEASSISTANT_STOP
    from homeassistant.exceptions import ConfigEntryNotReady

    server = BedServer(entry.data["token"])
    try:
        await server.start(entry.data["port"])
    except OSError as err:
        raise ConfigEntryNotReady(f"Ma Bed TCP bind failed: {err}") from err
    entry.runtime_data = server

    async def shutdown(event):
        await server.close()

    entry.async_on_unload(hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, shutdown))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass, entry):
    if await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        await entry.runtime_data.close()
        return True
    return False
