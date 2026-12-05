"""开关平台：空调、车窗总控、尾门。

控车指令执行后立即刷一次状态，并在 8 秒后再刷一次，等车辆状态回传。
写指令不做自动重试，避免重复开锁 / 重复开尾门。
"""
from __future__ import annotations

from homeassistant.components.switch import SwitchEntity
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
    async_add_entities(
        [
            WulingClimateSwitch(coordinator),
            WulingWindowSwitch(coordinator),
            WulingTailgateSwitch(coordinator),
        ]
    )


class _BaseSwitch(WulingEntity, SwitchEntity):
    async def _run(self, fn, delay: int = 8) -> None:
        await self.hass.async_add_executor_job(fn)
        await self.coordinator.async_request_refresh()

        @callback
        def _later(_now):
            self.hass.async_create_task(self.coordinator.async_request_refresh())

        async_call_later(self.hass, delay, _later)


class WulingClimateSwitch(_BaseSwitch):
    """空调开关。只做开关，不做温度滑杆：temperature 在不同车型语义不同（摄氏度 / 档位 / 固定值）。"""

    _attr_name = "空调"
    _attr_icon = "mdi:air-conditioner"

    def __init__(self, coordinator: WulingCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{self._vin}_climate"

    @property
    def is_on(self) -> bool | None:
        v = self.get("ac_status")
        if v is None:
            return None
        return str(v) in ("1", "2")

    async def async_turn_on(self, **kwargs) -> None:
        await self._run(self.coordinator.api.climate_on)

    async def async_turn_off(self, **kwargs) -> None:
        await self._run(self.coordinator.api.climate_off)


class WulingWindowSwitch(_BaseSwitch):
    """车窗总开关：开=全部降窗，关=全部升窗。"""

    _attr_name = "车窗"
    _attr_icon = "mdi:car-door"

    def __init__(self, coordinator: WulingCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{self._vin}_window"

    @property
    def is_on(self) -> bool | None:
        v = self.get("window_any_open")
        return None if v is None else bool(v)

    async def async_turn_on(self, **kwargs) -> None:
        await self._run(lambda: self.coordinator.api.window(1))

    async def async_turn_off(self, **kwargs) -> None:
        await self._run(lambda: self.coordinator.api.window(0))


class WulingTailgateSwitch(_BaseSwitch):
    """尾门开关：开=尾门升起，关=尾门关闭。"""

    _attr_name = "尾门"
    _attr_icon = "mdi:car-back"

    def __init__(self, coordinator: WulingCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{self._vin}_tailgate"

    @property
    def is_on(self) -> bool | None:
        v = self.get("trunk_open")
        return None if v is None else bool(v)

    async def async_turn_on(self, **kwargs) -> None:
        await self._run(lambda: self.coordinator.api.tailgate(1))

    async def async_turn_off(self, **kwargs) -> None:
        await self._run(lambda: self.coordinator.api.tailgate(0))
