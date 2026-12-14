"""Run with python -m tests.ha_smoke in an environment with Home Assistant."""
import asyncio
from pathlib import Path
from unittest.mock import Mock, patch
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
    assert len(entry.runtime_data.listeners) == 15
    table = "sensor.ma_bed_table_position"
    server = entry.runtime_data
    server._activate(Mock(is_closing=lambda: False))
    assert hass.states.get(table).state == "unknown"
    for value in (425.957, 0, 350.638, 310, 850):
        server._update(b"pw\x0014\x00" + str(value).encode())
        assert hass.states.get(table).state == str(value)
        assert "unit_of_measurement" not in hass.states.get(table).attributes
    from unittest.mock import AsyncMock
    server._active.drain = AsyncMock()
    for key, pin, maximum in (("upper", 11, 80), ("leg", 13, 45), ("table", 14, 850)):
        entity = f"number.ma_bed_{key}_control"
        server._update(b"vw\0" + str(pin).encode() + b"\x001")
        control = hass.states.get(entity)
        assert float(control.state) == 1
        assert control.attributes["mode"] == "slider"
        assert control.attributes["max"] == maximum
        await hass.services.async_call("number", "set_value", {
            "entity_id": entity, "value": 2
        }, blocking=True)
        assert server._active.write.call_args.args[0][5:] == b"vw\0" + str(pin).encode() + b"\x002"
        assert float(hass.states.get(entity).state) == 2
        assert hass.states.get(entity).attributes["requested_target"] == 2
        assert server.position(pin) is None
        server._update(b"vw\x0015\0" + str(pin).encode())
        assert hass.states.get(entity).attributes["feedback"] == "refreshing"
        server._update(b"vw\0" + str(pin).encode() + b"\x001")
        assert float(hass.states.get(entity).state) == 1
        assert server.position(pin) == 1
        cover = f"cover.ma_bed_{key}"
        for action, target in (("open_cover", maximum), ("close_cover", 0),
                               ("set_cover_position", (maximum + 1) // 2)):
            data = {"entity_id": cover}
            if action == "set_cover_position":
                data["position"] = 50
            await hass.services.async_call("cover", action, data, blocking=True)
            payload = b"vw\0" + str(pin).encode() + b"\0" + str(target).encode()
            assert server._active.write.call_args.args[0][5:] == payload
            server._update(payload)
            assert hass.states.get(cover).attributes["current_position"] == round(target * 100 / maximum)
        await hass.services.async_call("cover", "stop_cover", {"entity_id": cover}, blocking=True)
        assert not server.targets
    server._trace_pin("RX", 12, b"vw\x0015\x003.5")
    trace = hass.states.get("sensor.ma_bed_pin_trace")
    assert trace.state == "vw 15 3.5"
    assert trace.attributes["recent_events"][0].endswith("RX #12 vw 15 3.5")
    from custom_components.mabed.diagnostics import async_get_config_entry_diagnostics
    report = await async_get_config_entry_diagnostics(hass, entry)
    assert report["events"] == list(server.trace)
    assert entry.data["token"] not in str(report)
    server._activate(None)
    assert hass.states.get(table).state == "unavailable"
    assert hass.states.get(cover).state == "unavailable"
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert not server.trace_listeners
    await hass.async_stop()


with tempfile.TemporaryDirectory() as tmp:
    asyncio.run(main(tmp))
