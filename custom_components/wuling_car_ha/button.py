"""按钮平台：寻车、立即刷新、上电授权（挂在远程车控设备下）。"""
from __future__ import annotations

import logging

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import const
from .coordinator import WulingCoordinator
from .entity import WulingEntity

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator: WulingCoordinator = hass.data[const.DOMAIN][entry.entry_id]
    entities = [
        WulingFindCarButton(coordinator),
        WulingRefreshButton(coordinator),
        WulingIgnitionButton(coordinator),
    ]
    _LOGGER.debug("按钮平台挂载 %d 个实体：%s", len(entities),
                  [e.entity_id for e in entities])
    async_add_entities(entities)


class WulingFindCarButton(WulingEntity, ButtonEntity):
    _attr_name = "寻车"
    _attr_icon = "mdi:car-light-high"

    def __init__(self, coordinator: WulingCoordinator) -> None:
        super().__init__(coordinator, "control")
        self._attr_unique_id = f"{self._vin}_find_car"
        self.assign_entity_id("button", "05_find_car")

    async def async_press(self) -> None:
        _LOGGER.debug("用户操作：寻车（%s）", self.entity_id)
        await self.hass.async_add_executor_job(self.coordinator.api.search_car)


class WulingRefreshButton(WulingEntity, ButtonEntity):
    _attr_name = "立即刷新"
    _attr_icon = "mdi:refresh"

    def __init__(self, coordinator: WulingCoordinator) -> None:
        super().__init__(coordinator, "control")
        self._attr_unique_id = f"{self._vin}_refresh"
        self.assign_entity_id("button", "06_refresh")

    async def async_press(self) -> None:
        _LOGGER.debug("用户操作：立即刷新（%s）", self.entity_id)
        await self.coordinator.async_request_refresh()


class WulingIgnitionButton(WulingEntity, ButtonEntity):
    """远程上电授权，一键启动的前置动作。"""

    _attr_name = "上电授权"
    _attr_icon = "mdi:key-variant"
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator: WulingCoordinator) -> None:
        super().__init__(coordinator, "control")
        self._attr_unique_id = f"{self._vin}_ignition"
        self.assign_entity_id("button", "07_ignition")

    async def async_press(self) -> None:
        _LOGGER.debug("用户操作：上电授权（%s）", self.entity_id)
        await self.hass.async_add_executor_job(self.coordinator.api.authorize_ignition)
