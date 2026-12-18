"""Exercise Cync setup on the newer HA runtime without a pytest plugin."""

import asyncio
from pathlib import Path
from tempfile import TemporaryDirectory
from types import MappingProxyType, SimpleNamespace
from unittest.mock import AsyncMock, patch

from homeassistant import bootstrap, loader
from homeassistant.config_entries import ConfigEntries, ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr

from custom_components import cync_lan
from custom_components.cync_lan import light
from custom_components.cync_lan.const import DOMAIN


def entry_for(account):
    return ConfigEntry(
        version=1, minor_version=1, domain=DOMAIN, title=account,
        data={"account_username": account, "account_password": "unused"},
        options={"enable_group_combo": True, "export_refresh_interval": 0},
        source="user", unique_id=account, discovery_keys=MappingProxyType({}), subentries_data=None,
    )


async def check(directory):
    hass = HomeAssistant(directory)
    loader.async_setup(hass)
    hass.config_entries = ConfigEntries(hass, {})
    assert await bootstrap.async_load_base_functionality(hass)
    registry = dr.async_get(hass)
    entry, other = entry_for("first"), entry_for("second")
    # Register entries without starting discovery. Set up the first explicitly below.
    with patch.object(hass.config_entries, "async_setup", new=AsyncMock()):
        await hass.config_entries.async_add(entry)
        await hass.config_entries.async_add(other)

    ident = (DOMAIN, f"{entry.entry_id}_42")
    # The same identifier may now belong to two distinct configuration entries.
    peer = registry.async_get_or_create(config_entry_id=other.entry_id, identifiers={ident})
    node = SimpleNamespace(
        id=42, name="Test light", mac=None, wifi_mac=None, bt_only=False,
        version_str="1", is_light=True, supports_temperature=False, supports_rgb=False,
        metadata=SimpleNamespace(supported=True, model_string="Test"),
    )
    server = SimpleNamespace(
        node_devices={42: node}, running=True, start=AsyncMock(), stop=AsyncMock()
    )
    mesh = Path(directory) / "mesh.yaml"
    mesh.write_text("exported_homes: {}")
    # Use the real config entry and light setup, with an in-memory TCP server.
    # Watch the registry warning hook even if the integration catches errors.
    with (
        patch("cync_lan.const.CYNC_CONFIG_FILE_PATH", str(mesh)),
        patch("cync_lan.server.nCyncServer", return_value=server),
        patch.object(hass.config_entries, "async_forward_entry_setups", new=AsyncMock()),
        patch.object(hass.config_entries, "async_unload_platforms", return_value=True),
        patch.object(dr, "report_usage") as deprecated,
    ):
        assert await cync_lan.async_setup_entry(hass, entry)
        try:
            assert hass.services.has_service(DOMAIN, "set_group_combo")
            lights = []
            await light.async_setup_entry(hass, entry, lights.extend)
            [lamp] = lights
            bridge = registry.async_get_device_by_identifier(
                (DOMAIN, entry.entry_id), entry.entry_id
            )
            assert bridge is not None
            device = registry.async_get_or_create_from_info(
                config_entry_id=entry.entry_id, device_info=lamp.device_info
            )
            assert device.via_device_id == bridge.id
            assert device.identifiers == {ident}
            deprecated.assert_not_called()
            cync_lan._remove_stale_devices(hass, entry, {42})
            assert registry.async_get_device_by_identifier(ident, entry.entry_id) is None
            assert registry.async_get_device_by_identifier(ident, other.entry_id) == peer
            deprecated.assert_not_called()
        finally:
            assert await cync_lan.async_unload_entry(hass, entry)
    assert not hass.services.has_service(DOMAIN, "set_group_combo")
    await hass.async_block_till_done()
    await hass.async_stop(force=True)


if __name__ == "__main__":
    with TemporaryDirectory() as config_dir:
        asyncio.run(check(config_dir))
    print("Verified bridge link, scoped removal, group action and unload")
