"""开关平台：车窗总控、尾门（空调由 climate 平台的气候实体提供）。

控车指令执行后立即刷一次状态，并在 8 秒后再刷一次，等车辆状态回传。
写指令不做自动重试，避免重复开锁 / 重复开尾门。
"""
from __future__ import annotations

import logging

from homeassistant.components.switch import SwitchEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.event import async_call_later

from . import const
from .coordinator import WulingCoordinator
from .entity import WulingEntity

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator: WulingCoordinator = hass.data[const.DOMAIN][entry.entry_id]
    entities = [
        WulingWindowSwitch(coordinator),
        WulingTailgateSwitch(coordinator),
    ]
    _LOGGER.debug("开关平台挂载 %d 个实体：%s", len(entities),
                  [e.entity_id for e in entities])
    async_add_entities(entities)


class _BaseSwitch(WulingEntity, SwitchEntity):
    async def _run(self, fn, delay: int = 8) -> None:
        await self.hass.async_add_executor_job(fn)
        await self.coordinator.async_request_refresh()

        @callback
        def _later(_now):
            self.hass.async_create_task(self.coordinator.async_request_refresh())

        async_call_later(self.hass, delay, _later)


class WulingWindowSwitch(_BaseSwitch):
    """车窗总开关：开=全部降窗，关=全部升窗。"""

    _attr_name = "车窗"
    _attr_icon = "mdi:car-door"

    def __init__(self, coordinator: WulingCoordinator) -> None:
        super().__init__(coordinator, "control")
        self._attr_unique_id = f"{self._vin}_window"
        self.assign_entity_id("switch", "03_window")

    @property
    def is_on(self) -> bool | None:
        v = self.get("window_any_open")
        return None if v is None else bool(v)

    async def async_turn_on(self, **kwargs) -> None:
        _LOGGER.debug("用户操作：车窗降下（%s）", self.entity_id)
        await self._run(lambda: self.coordinator.api.window(1))

    async def async_turn_off(self, **kwargs) -> None:
        _LOGGER.debug("用户操作：车窗升起（%s）", self.entity_id)
        await self._run(lambda: self.coordinator.api.window(0))


class WulingTailgateSwitch(_BaseSwitch):
    """尾门开关：开=尾门升起，关=尾门关闭。"""

    _attr_name = "尾门"
    _attr_icon = "mdi:car-back"

    def __init__(self, coordinator: WulingCoordinator) -> None:
        super().__init__(coordinator, "control")
        self._attr_unique_id = f"{self._vin}_tailgate"
        self.assign_entity_id("switch", "04_tailgate")

    @property
    def is_on(self) -> bool | None:
        v = self.get("trunk_open")
        return None if v is None else bool(v)

    async def async_turn_on(self, **kwargs) -> None:
        _LOGGER.debug("用户操作：尾门升起（%s）", self.entity_id)
        await self._run(lambda: self.coordinator.api.tailgate(1))

    async def async_turn_off(self, **kwargs) -> None:
        _LOGGER.debug("用户操作：尾门关闭（%s）", self.entity_id)
        await self._run(lambda: self.coordinator.api.tailgate(0))
