"""集成入口：创建 API 客户端与协调器，挂载平台实体。"""
from __future__ import annotations

import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME, Platform
from homeassistant.core import HomeAssistant

from . import const
from .api import WulingAPI
from .coordinator import WulingCoordinator

_LOGGER = logging.getLogger(__name__)

PLATFORMS = [
    Platform.SENSOR,
    Platform.BINARY_SENSOR,
    Platform.LOCK,
    Platform.CLIMATE,
    Platform.SWITCH,
    Platform.BUTTON,
    Platform.DEVICE_TRACKER,
]


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    api = WulingAPI(entry.data[CONF_USERNAME], entry.data[CONF_PASSWORD])
    interval = entry.options.get(const.CONF_SCAN_INTERVAL, const.DEFAULT_SCAN_INTERVAL)
    enable_mqtt = entry.options.get(const.CONF_ENABLE_MQTT, True)
    amap_key = entry.options.get(const.CONF_AMAP_KEY, "")

    coordinator = WulingCoordinator(hass, api, interval, enable_mqtt, amap_key)
    # 首次拉取：鉴权失败走 ConfigEntryAuthFailed，网络类失败 HA 会自动重试
    await coordinator.async_config_entry_first_refresh()
    await coordinator.async_setup_mqtt()

    hass.data.setdefault(const.DOMAIN, {})[entry.entry_id] = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    coordinator: WulingCoordinator = hass.data[const.DOMAIN][entry.entry_id]
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        await coordinator.async_shutdown()
        hass.data[const.DOMAIN].pop(entry.entry_id, None)
    return unload_ok
