"""二元传感器平台：充电 / 门窗 / 门锁 / 灯光 / 诊断 / 胎压报警 / 档案标识。

状态映射约定：
- PROBLEM 类：解码值 True=正常，PROBLEM 设备类要求 True=有问题，因此默认取反；
  ``problem_raw=True`` 的实体解码值已经是「故障=1」，直接展示，不再取反。
- LOCK 类：HA 约定 on=已解锁、off=已锁定，与解码值「True=已锁」方向相反，需要取反。

``group`` 只用于实体 ID 后缀（保证 ID 唯一），所有实体仍挂同一台主设备；
``obj_id`` 固定实体在设备页内的排列顺序。
"""
from __future__ import annotations

import logging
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

_LOGGER = logging.getLogger(__name__)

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
    obj_id: str = ""


BINARY: tuple[Desc, ...] = (
    # ---- 主设备：充电与整车状态 ----
    Desc("charging", "充电中", BinarySensorDeviceClass.BATTERY_CHARGING, None,
         None, False, "main", "01_charging"),
    Desc("plugged", "充电枪已连接", BinarySensorDeviceClass.PLUG, "mdi:power-plug",
         None, False, "main", "02_plugged"),
    Desc("sentry_mode", "哨兵模式", None, "mdi:shield-car",
         None, False, "main", "03_sentry_mode"),

    # ---- 车门系统：左前 / 右前 / 左后 / 右后；尾门收尾 ----
    Desc("door_any_open", "车门未关", BinarySensorDeviceClass.DOOR, None,
         None, False, "door", "00_any_open"),
    Desc("door1_open", "左前门", BinarySensorDeviceClass.DOOR, None,
         None, False, "door", "01_open"),
    Desc("door1_locked", "左前门锁", BinarySensorDeviceClass.LOCK, None,
         None, False, "door", "01_lock"),
    Desc("door2_open", "右前门", BinarySensorDeviceClass.DOOR, None,
         None, False, "door", "02_open"),
    Desc("door2_locked", "右前门锁", BinarySensorDeviceClass.LOCK, None,
         None, False, "door", "02_lock"),
    Desc("door3_open", "左后门", BinarySensorDeviceClass.DOOR, None,
         None, False, "door", "03_open"),
    Desc("door3_locked", "左后门锁", BinarySensorDeviceClass.LOCK, None,
         None, False, "door", "03_lock"),
    Desc("door4_open", "右后门", BinarySensorDeviceClass.DOOR, None,
         None, False, "door", "04_open"),
    Desc("door4_locked", "右后门锁", BinarySensorDeviceClass.LOCK, None,
         None, False, "door", "04_lock"),
    Desc("trunk_open", "尾门未关", BinarySensorDeviceClass.DOOR, "mdi:car-back",
         None, False, "door", "90_trunk_open"),
    Desc("trunk_locked", "尾门锁", BinarySensorDeviceClass.LOCK, "mdi:car-back",
         None, False, "door", "91_trunk_lock"),

    # ---- 车窗系统 ----
    Desc("window_any_open", "车窗未关", BinarySensorDeviceClass.WINDOW, None,
         None, False, "window", "00_any_open"),
    Desc("window1_open", "左前窗", BinarySensorDeviceClass.WINDOW, None,
         None, False, "window", "01_open"),
    Desc("window2_open", "右前窗", BinarySensorDeviceClass.WINDOW, None,
         None, False, "window", "02_open"),
    Desc("window3_open", "左后窗", BinarySensorDeviceClass.WINDOW, None,
         None, False, "window", "03_open"),
    Desc("window4_open", "右后窗", BinarySensorDeviceClass.WINDOW, None,
         None, False, "window", "04_open"),

    # ---- 灯光系统 ----
    Desc("light_front_fog", "前雾灯", BinarySensorDeviceClass.LIGHT,
         "mdi:car-light-fog", None, False, "light", "01_front_fog"),
    Desc("light_left_turn", "左转向灯", BinarySensorDeviceClass.LIGHT,
         "mdi:car-arrow-left", None, False, "light", "02_left_turn"),
    Desc("light_right_turn", "右转向灯", BinarySensorDeviceClass.LIGHT,
         "mdi:car-arrow-right", None, False, "light", "03_right_turn"),
    Desc("light_position", "示廓灯", BinarySensorDeviceClass.LIGHT,
         "mdi:car-parking-lights", None, False, "light", "04_position"),
    Desc("light_dip_head", "远光灯", BinarySensorDeviceClass.LIGHT,
         "mdi:car-light-high", None, False, "light", "05_high_beam"),
    Desc("light_low_beam", "近光灯", BinarySensorDeviceClass.LIGHT,
         "mdi:car-light-dimmed", None, False, "light", "06_low_beam"),

    # ---- 轮胎系统：胎压报警 ----
    Desc("tire_status_lf", "左前胎压报警", BinarySensorDeviceClass.PROBLEM,
         "mdi:car-tire-alert", None, True, "tire", "01_status_lf"),
    Desc("tire_status_rf", "右前胎压报警", BinarySensorDeviceClass.PROBLEM,
         "mdi:car-tire-alert", None, True, "tire", "02_status_rf"),
    Desc("tire_status_lr", "左后胎压报警", BinarySensorDeviceClass.PROBLEM,
         "mdi:car-tire-alert", None, True, "tire", "03_status_lr"),
    Desc("tire_status_rr", "右后胎压报警", BinarySensorDeviceClass.PROBLEM,
         "mdi:car-tire-alert", None, True, "tire", "04_status_rr"),

    # ---- 自检诊断 ----
    Desc("vec_charge_sts", "充电状态信号", BinarySensorDeviceClass.BATTERY_CHARGING,
         "mdi:battery-charging", DIAG, False, "diagnostic", "01_vec_charge_sts"),
    Desc("engine_power_ok", "动力系统正常", BinarySensorDeviceClass.PROBLEM,
         "mdi:engine", DIAG, False, "diagnostic", "02_engine_power_ok"),
    Desc("engine_temp_ok", "发动机温度正常", BinarySensorDeviceClass.PROBLEM,
         "mdi:coolant-temperature", DIAG, False, "diagnostic", "03_engine_temp_ok"),
    Desc("abs_ok", "ABS 正常", BinarySensorDeviceClass.PROBLEM,
         "mdi:car-brake-abs", DIAG, False, "diagnostic", "04_abs_ok"),
    Desc("power_steering_ok", "转向助力正常", BinarySensorDeviceClass.PROBLEM,
         "mdi:steering", DIAG, False, "diagnostic", "05_power_steering_ok"),
    Desc("battery_check_ok", "电池电压正常", BinarySensorDeviceClass.PROBLEM,
         "mdi:car-battery", DIAG, False, "diagnostic", "06_battery_check_ok"),
    Desc("battery_temp_ok", "电池温度正常", BinarySensorDeviceClass.PROBLEM,
         "mdi:thermometer", DIAG, False, "diagnostic", "07_battery_temp_ok"),
    Desc("support_mqtt", "支持 MQTT", None, "mdi:wifi",
         DIAG, False, "diagnostic", "08_support_mqtt"),
    Desc("support_hybrid_mileage", "支持混动里程", None, "mdi:gauge",
         DIAG, False, "diagnostic", "09_support_hybrid_mileage"),
    Desc("support_auto_air", "支持自动空调", None, "mdi:air-conditioner",
         DIAG, False, "diagnostic", "10_support_auto_air"),
    Desc("finish_bind", "已完成绑定", None, "mdi:check-circle",
         DIAG, False, "diagnostic", "11_finish_bind"),
    Desc("is_auth_identity", "已实名认证", None, "mdi:shield-account",
         DIAG, False, "diagnostic", "12_is_auth_identity"),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator: WulingCoordinator = hass.data[const.DOMAIN][entry.entry_id]
    entities = [WulingBinary(coordinator, d) for d in BINARY]
    _LOGGER.debug("二元传感器平台挂载 %d 个实体：%s", len(entities),
                  [e.entity_id for e in entities])
    async_add_entities(entities)


class WulingBinary(WulingEntity, BinarySensorEntity):
    def __init__(self, coordinator: WulingCoordinator, desc: Desc) -> None:
        super().__init__(coordinator, desc.group)
        self.desc = desc
        self._attr_name = desc.name
        self._attr_device_class = desc.device_class
        self._attr_icon = desc.icon
        self._attr_entity_category = desc.category
        self._attr_unique_id = f"{self._vin}_{desc.key}"
        if desc.obj_id:
            self.assign_entity_id("binary_sensor", desc.obj_id)

    @property
    def is_on(self) -> bool | None:
        v = self.get(self.desc.key)
        if v is None:
            return None
        if self.desc.device_class == BinarySensorDeviceClass.PROBLEM:
            if self.desc.problem_raw:
                return bool(v)
            return not bool(v)
        if self.desc.device_class == BinarySensorDeviceClass.LOCK:
            # HA：on=已解锁、off=已锁定；解码值 True=已锁，因此取反
            return not bool(v)
        return bool(v)
