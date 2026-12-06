"""车门锁实体。锁定字段统一约定：0=已锁、1=未锁；分门锁/尾门锁在 coordinator 里解码为布尔。"""
from __future__ import annotations

import logging

from homeassistant.components.lock import LockEntity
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
    entity = WulingLock(coordinator)
    _LOGGER.debug("门锁平台挂载实体：%s", entity.entity_id)
    async_add_entities([entity])


class WulingLock(WulingEntity, LockEntity):
    _attr_name = "车门锁"

    def __init__(self, coordinator: WulingCoordinator) -> None:
        super().__init__(coordinator, "control")
        self._attr_unique_id = f"{self._vin}_door_lock"
        self.assign_entity_id("lock", "01_door_lock")

    @property
    def is_locked(self) -> bool | None:
        v = self.get("door_lock")
        if v is None:
            return None
        return str(v) == "0"

    @property
    def extra_state_attributes(self):
        """保留门锁原始值，方便核对锁定语义是否反了。"""
        return {
            "door_lock_raw": self.get("door_lock_raw"),
            "door1_lock_raw": self.get("door1_lock_raw"),
            "door2_lock_raw": self.get("door2_lock_raw"),
            "door3_lock_raw": self.get("door3_lock_raw"),
            "door4_lock_raw": self.get("door4_lock_raw"),
            "trunk_lock_raw": self.get("trunk_lock_raw"),
        }

    async def async_lock(self, **kwargs) -> None:
        _LOGGER.debug("用户操作：落锁（%s）", self.entity_id)
        await self._run(self.coordinator.api.lock)

    async def async_unlock(self, **kwargs) -> None:
        _LOGGER.debug("用户操作：解锁（%s）", self.entity_id)
        await self._run(self.coordinator.api.unlock)

    async def _run(self, fn) -> None:
        await self.hass.async_add_executor_job(fn)
        await self.coordinator.async_request_refresh()

        @callback
        def _later(_now):
            self.hass.async_create_task(self.coordinator.async_request_refresh())

        async_call_later(self.hass, 6, _later)
