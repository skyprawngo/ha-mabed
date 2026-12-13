"""Run with python -m tests.ha_smoke in an environment with Home Assistant."""
import asyncio
from pathlib import Path
from unittest.mock import patch
import tempfile

from homeassistant import config_entries, loader, setup
from homeassistant.core import HomeAssistant


async def main(path):
    Path(path, "custom_components").symlink_to(Path.cwd() / "custom_components")
    hass = HomeAssistant(path)
    loader.async_setup(hass)
    hass.config_entries = config_entries.ConfigEntries(hass, {})
    await hass.config_entries.async_initialize()
    from homeassistant.helpers import area_registry, device_registry, entity_registry, issue_registry
    for registry in (area_registry, device_registry, entity_registry, issue_registry):
        await registry.async_load(hass)
    for domain in ("homeassistant", "persistent_notification"):
        assert await setup.async_setup_component(hass, domain, {})
    flow = hass.config_entries.flow
    form = await flow.async_init("mabed", context={"source": "user"})
    start = asyncio.start_server
    with patch("asyncio.start_server", lambda cb, host, port: start(cb, "127.0.0.1", 0)):
        result = await flow.async_configure(form["flow_id"], {"token": "a"*32, "port": 18081})
    await hass.async_block_till_done()
    entry = result["result"]
    print(entry.state, hass.states.async_entity_ids())
    assert len(entry.runtime_data.listeners) == 6
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_stop()


with tempfile.TemporaryDirectory() as tmp:
    asyncio.run(main(tmp))
