"""二元传感器平台：充电 / 门窗 / 门锁 / 灯光 / 诊断 / 胎压报警 / 档案标识。

诊断类实体：解码值 True=正常，PROBLEM 设备类要求 True=有问题，因此默认取反；
`problem_raw=True` 的实体解码值已经是「故障=1」，直接展示，不再取反。
``group`` 决定实体挂到哪个子设备。
"""
from __future__ import annotations

from dataclasses import dataclass

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import const
from .coordinator import WulingCoordinator
from .entity import WulingEntity

DIAG = EntityCategory.DIAGNOSTIC


@dataclass(frozen=True)
class Desc:
    key: str
    name: str
    device_class: BinarySensorDeviceClass | None = None
    icon: str | None = None
    category: EntityCategory | None = None
    # PROBLEM 类：False=解码值 True 表示正常（实体取反）；True=解码值 True 表示故障
    problem_raw: bool = False
    group: str = "main"


BINARY: tuple[Desc, ...] = (
    # ---- 主设备：充电与整车状态 ----
    Desc("charging", "充电中", BinarySensorDeviceClass.BATTERY_CHARGING, None),
    Desc("plugged", "充电枪已连接", BinarySensorDeviceClass.PLUG, "mdi:power-plug"),
    Desc("door_any_open", "车门未关", BinarySensorDeviceClass.DOOR, None),
    Desc("trunk_open", "尾门未关", BinarySensorDeviceClass.DOOR, "mdi:car-back"),
    Desc("window_any_open", "车窗未关", BinarySensorDeviceClass.WINDOW, None),
    Desc("sentry_mode", "哨兵模式", None, "mdi:shield-car"),
    # ---- 门窗系统 ----
    Desc("door1_open", "左前门", BinarySensorDeviceClass.DOOR, None, DIAG, False, "door_window"),
    Desc("door2_open", "右前门", BinarySensorDeviceClass.DOOR, None, DIAG, False, "door_window"),
    Desc("door3_open", "左后门", BinarySensorDeviceClass.DOOR, None, DIAG, False, "door_window"),
    Desc("door4_open", "右后门", BinarySensorDeviceClass.DOOR, None, DIAG, False, "door_window"),
    Desc("window1_open", "左前窗", BinarySensorDeviceClass.WINDOW, None, DIAG, False, "door_window"),
    Desc("window2_open", "右前窗", BinarySensorDeviceClass.WINDOW, None, DIAG, False, "door_window"),
    Desc("window3_open", "左后窗", BinarySensorDeviceClass.WINDOW, None, DIAG, False, "door_window"),
    Desc("window4_open", "右后窗", BinarySensorDeviceClass.WINDOW, None, DIAG, False, "door_window"),
    Desc("door1_locked", "左前门锁", BinarySensorDeviceClass.LOCK, None, DIAG, False, "door_window"),
    Desc("door2_locked", "右前门锁", BinarySensorDeviceClass.LOCK, None, DIAG, False, "door_window"),
    Desc("door3_locked", "左后门锁", BinarySensorDeviceClass.LOCK, None, DIAG, False, "door_window"),
    Desc("door4_locked", "右后门锁", BinarySensorDeviceClass.LOCK, None, DIAG, False, "door_window"),
    Desc("trunk_locked", "尾门锁", BinarySensorDeviceClass.LOCK, "mdi:car-back", DIAG, False, "door_window"),
    # ---- 灯光系统（左右转向灯相邻排列） ----
    Desc("light_front_fog", "前雾灯", BinarySensorDeviceClass.LIGHT, "mdi:car-light-fog", None, False, "light"),
    Desc("light_left_turn", "左转向灯", BinarySensorDeviceClass.LIGHT, "mdi:car-arrow-left", None, False, "light"),
    Desc("light_right_turn", "右转向灯", BinarySensorDeviceClass.LIGHT, "mdi:car-arrow-right", None, False, "light"),
    Desc("light_position", "示廓灯", BinarySensorDeviceClass.LIGHT, "mdi:car-parking-lights", None, False, "light"),
    Desc("light_dip_head", "远光灯", BinarySensorDeviceClass.LIGHT, "mdi:car-light-high", None, False, "light"),
    Desc("light_low_beam", "近光灯", BinarySensorDeviceClass.LIGHT, "mdi:car-light-dimmed", None, False, "light"),
    # ---- 轮胎系统：胎压报警 ----
    Desc("tire_status_lf", "左前胎压报警", BinarySensorDeviceClass.PROBLEM,
         "mdi:car-tire-alert", DIAG, True, "tire"),
    Desc("tire_status_rf", "右前胎压报警", BinarySensorDeviceClass.PROBLEM,
         "mdi:car-tire-alert", DIAG, True, "tire"),
    Desc("tire_status_lr", "左后胎压报警", BinarySensorDeviceClass.PROBLEM,
         "mdi:car-tire-alert", DIAG, True, "tire"),
    Desc("tire_status_rr", "右后胎压报警", BinarySensorDeviceClass.PROBLEM,
         "mdi:car-tire-alert", DIAG, True, "tire"),
    # ---- 诊断与状态 ----
    Desc("vec_charge_sts", "充电状态信号", BinarySensorDeviceClass.BATTERY_CHARGING,
         "mdi:battery-charging", DIAG, False, "diagnostic"),
    Desc("engine_power_ok", "动力系统正常", BinarySensorDeviceClass.PROBLEM,
         "mdi:engine", DIAG, False, "diagnostic"),
    Desc("engine_temp_ok", "发动机温度正常", BinarySensorDeviceClass.PROBLEM,
         "mdi:coolant-temperature", DIAG, False, "diagnostic"),
    Desc("abs_ok", "ABS 正常", BinarySensorDeviceClass.PROBLEM, "mdi:car-brake-abs", DIAG, False, "diagnostic"),
    Desc("power_steering_ok", "转向助力正常", BinarySensorDeviceClass.PROBLEM,
         "mdi:steering", DIAG, False, "diagnostic"),
    Desc("battery_check_ok", "电池电压正常", BinarySensorDeviceClass.PROBLEM,
         "mdi:car-battery", DIAG, False, "diagnostic"),
    Desc("battery_temp_ok", "电池温度正常", BinarySensorDeviceClass.PROBLEM,
         "mdi:thermometer", DIAG, False, "diagnostic"),
    Desc("support_mqtt", "支持 MQTT", None, "mdi:wifi", DIAG, False, "diagnostic"),
    Desc("support_hybrid_mileage", "支持混动里程", None, "mdi:gauge", DIAG, False, "diagnostic"),
    Desc("support_auto_air", "支持自动空调", None, "mdi:air-conditioner", DIAG, False, "diagnostic"),
    Desc("finish_bind", "已完成绑定", None, "mdi:check-circle", DIAG, False, "diagnostic"),
    Desc("is_auth_identity", "已实名认证", None, "mdi:shield-account", DIAG, False, "diagnostic"),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator: WulingCoordinator = hass.data[const.DOMAIN][entry.entry_id]
    async_add_entities(WulingBinary(coordinator, d) for d in BINARY)


class WulingBinary(WulingEntity, BinarySensorEntity):
    def __init__(self, coordinator: WulingCoordinator, desc: Desc) -> None:
        super().__init__(coordinator, desc.group)
        self.desc = desc
        self._attr_name = desc.name
        self._attr_device_class = desc.device_class
        self._attr_icon = desc.icon
        self._attr_entity_category = desc.category
        self._attr_unique_id = f"{self._vin}_{desc.key}"

    @property
    def is_on(self) -> bool | None:
        v = self.get(self.desc.key)
        if v is None:
            return None
        if self.desc.device_class == BinarySensorDeviceClass.PROBLEM:
            if self.desc.problem_raw:
                return bool(v)
            return not bool(v)
        return bool(v)
