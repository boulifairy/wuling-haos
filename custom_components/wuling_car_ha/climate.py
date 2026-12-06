"""空调气候实体：开关 + 制冷 / 制热 / 自动 + 目标温度 + 风量档位。

对接车厂 ``/car/control/acc`` 接口，字段与五菱 App / 参考项目对齐：

- ``acStatus``：0=关、1=制冷、2=制热；
- ``accCntTemp``：目标温度，范围 17~33℃，步进 1℃；
- ``interiorTemperature``：车内当前温度；
- ``blowerLvl``：风量 1~7 档；
- 快速制冷：17℃ + 最大风量；快速制热：33℃ + 最大风量（对应 App 快速模式）。

风量档位服务端不下发回读，实体内保留最近一次设置值，缺省按 3 档下发。
"""
from __future__ import annotations

import logging

from homeassistant.components.climate import (
    ATTR_TEMPERATURE,
    HVACAction,
    HVACMode,
    ClimateEntity,
    ClimateEntityFeature,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import UnitOfTemperature
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.event import async_call_later

from . import const
from .coordinator import WulingCoordinator
from .entity import WulingEntity

_LOGGER = logging.getLogger(__name__)

# acStatus → HA HVAC 模式
_HVAC_MAP = {0: HVACMode.OFF, 1: HVACMode.COOL, 2: HVACMode.HEAT}
_HVAC_ACTION_MAP = {
    HVACMode.COOL: HVACAction.COOLING,
    HVACMode.HEAT: HVACAction.HEATING,
}
_FAN_MODES = ["1", "2", "3", "4", "5", "6", "7"]
DEFAULT_FAN = "3"


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator: WulingCoordinator = hass.data[const.DOMAIN][entry.entry_id]
    entity = WulingClimate(coordinator)
    _LOGGER.debug("空调平台挂载实体：%s", entity.entity_id)
    async_add_entities([entity])


class WulingClimate(WulingEntity, ClimateEntity):
    _attr_name = "空调"
    _attr_icon = "mdi:air-conditioner"
    _attr_hvac_modes = [HVACMode.OFF, HVACMode.AUTO, HVACMode.COOL, HVACMode.HEAT]
    _attr_fan_modes = _FAN_MODES
    _attr_min_temp = 17
    _attr_max_temp = 33
    _attr_target_temperature_step = 1
    _attr_native_temperature_unit = UnitOfTemperature.CELSIUS

    def __init__(self, coordinator: WulingCoordinator) -> None:
        super().__init__(coordinator, "control")
        self._attr_unique_id = f"{self._vin}_climate"
        self.assign_entity_id("climate", "02_climate")
        self._attr_supported_features = (
            ClimateEntityFeature.TARGET_TEMPERATURE | ClimateEntityFeature.FAN_MODE
        )
        # HA 2026 要求这些属性在实例上初始化，协调器刷新时在 _handle_coordinator_update 同步
        self._attr_fan_mode: str | None = None
        self._attr_hvac_mode: HVACMode | None = None
        self._attr_native_target_temperature: float | None = None

    # ---- 状态回读 ----

    @callback
    def _handle_coordinator_update(self) -> None:
        """协调器刷新后把回读值同步到 _attr_ 属性，再写 HA 状态。"""
        self._attr_hvac_mode = self.hvac_mode
        self._attr_native_target_temperature = self.native_target_temperature
        self.async_write_ha_state()

    @property
    def hvac_mode(self) -> HVACMode | None:
        v = self.get("ac_status")
        if v is None:
            return None
        return _HVAC_MAP.get(int(v))

    @property
    def hvac_action(self) -> HVACAction | None:
        return _HVAC_ACTION_MAP.get(self.hvac_mode)

    @property
    def native_current_temperature(self) -> float | None:
        return self.get("interior_temp")

    @property
    def native_target_temperature(self) -> float | None:
        return self.get("ac_target_temp")

    @property
    def fan_mode(self) -> str | None:
        return self._attr_fan_mode

    def _status_for_current_mode(self) -> int:
        """沿用当前模式下发指令：制热 status=2，其余按制冷 status=1。"""
        return 2 if self.hvac_mode == HVACMode.HEAT else 1

    # ---- 控制 ----

    async def _run(self, fn, delay: int = 8) -> None:
        await self.hass.async_add_executor_job(fn)
        await self.coordinator.async_request_refresh()

        @callback
        def _later(_now):
            self.hass.async_create_task(self.coordinator.async_request_refresh())

        async_call_later(self.hass, delay, _later)

    async def async_set_hvac_mode(self, hvac_mode: HVACMode) -> None:
        _LOGGER.debug("用户操作：空调模式=%s（%s）", hvac_mode, self.entity_id)
        api = self.coordinator.api
        if hvac_mode == HVACMode.OFF:
            await self._run(api.climate_off)
            return
        if hvac_mode == HVACMode.COOL:
            # 快速制冷：17℃、最大风量
            await self._run(lambda: api.climate_control(
                acc_on_off=1, status=1, temperature=17, blower_lvl=7, duration=20,
            ))
            return
        if hvac_mode == HVACMode.HEAT:
            # 快速制热：33℃、最大风量
            await self._run(lambda: api.climate_control(
                acc_on_off=1, status=2, temperature=33, blower_lvl=7, duration=20,
            ))
            return
        # AUTO：保持当前目标温度与风量开启
        await self._run(lambda: api.climate_control(
            acc_on_off=1, status=self._status_for_current_mode(),
            temperature=self.native_target_temperature,
            blower_lvl=self._attr_fan_mode or DEFAULT_FAN,
        ))

    async def async_set_temperature(self, **kwargs) -> None:
        num = kwargs.get(ATTR_TEMPERATURE)
        if num is None:
            return
        _LOGGER.debug("用户操作：空调目标温度=%s℃（%s）", num, self.entity_id)
        await self._run(lambda: self.coordinator.api.climate_control(
            acc_on_off=1, status=self._status_for_current_mode(),
            temperature=num, blower_lvl=self._attr_fan_mode or DEFAULT_FAN,
        ))

    async def async_set_fan_mode(self, fan_mode: str) -> None:
        _LOGGER.debug("用户操作：空调风量=%s 档（%s）", fan_mode, self.entity_id)
        self._attr_fan_mode = fan_mode
        await self._run(lambda: self.coordinator.api.climate_control(
            acc_on_off=1, status=self._status_for_current_mode(),
            temperature=self.native_target_temperature,
            blower_lvl=fan_mode,
        ))
