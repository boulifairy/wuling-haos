"""车门锁实体。状态语义：`doorLockStatus` 为 0 表示已锁，1 表示未锁（官方定义，勿改）。"""
from __future__ import annotations

from homeassistant.components.lock import LockEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.event import async_call_later

from . import const
from .coordinator import WulingCoordinator
from .entity import WulingEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator: WulingCoordinator = hass.data[const.DOMAIN][entry.entry_id]
    async_add_entities([WulingLock(coordinator)])


class WulingLock(WulingEntity, LockEntity):
    _attr_name = "车门锁"

    def __init__(self, coordinator: WulingCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{self._vin}_door_lock"

    @property
    def is_locked(self) -> bool | None:
        v = self.get("door_lock")
        if v is None:
            return None
        return str(v) == "0"

    async def async_lock(self, **kwargs) -> None:
        await self._run(self.coordinator.api.lock)

    async def async_unlock(self, **kwargs) -> None:
        await self._run(self.coordinator.api.unlock)

    async def _run(self, fn) -> None:
        await self.hass.async_add_executor_job(fn)
        await self.coordinator.async_request_refresh()

        @callback
        def _later(_now):
            self.hass.async_create_task(self.coordinator.async_request_refresh())

        async_call_later(self.hass, 6, _later)
