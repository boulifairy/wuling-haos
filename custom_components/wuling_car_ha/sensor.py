"""传感器平台：电池 / 续航 / 里程 / 温度 / 充电 / 胎压 / 诊断 / 档位等。

新增数值类实体时：先在 coordinator.decode 里补解码字段，再在下方 SENSORS 登记一条 Desc。
``group`` 只用于实体 ID 后缀（保证 ID 唯一），所有实体仍挂同一台主设备；
``obj_id`` 固定实体在设备页内的排列顺序。
"""
from __future__ import annotations

import logging
from dataclasses import dataclass

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    PERCENTAGE,
    UnitOfElectricCurrent,
    UnitOfElectricPotential,
    UnitOfEnergy,
    UnitOfLength,
    UnitOfPower,
    UnitOfPressure,
    UnitOfTemperature,
    UnitOfTime,
)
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
    unit: str | None = None
    device_class: SensorDeviceClass | None = None
    state_class: SensorStateClass | None = None
    icon: str | None = None
    category: EntityCategory | None = None
    group: str = "main"
    obj_id: str = ""


SENSORS: tuple[Desc, ...] = (
    # ---- 主设备：重要总览状态 ----
    Desc("battery", "电量", PERCENTAGE, SensorDeviceClass.BATTERY,
         SensorStateClass.MEASUREMENT, "mdi:battery", None, "main", "01_battery"),
    Desc("left_battery_power", "剩余电量", UnitOfEnergy.KILO_WATT_HOUR,
         None, SensorStateClass.MEASUREMENT,
         "mdi:battery-charging", None, "main", "02_left_battery_power"),
    Desc("left_mileage", "纯电续航", UnitOfLength.KILOMETERS,
         SensorDeviceClass.DISTANCE, SensorStateClass.MEASUREMENT,
         "mdi:lightning-bolt", None, "main", "03_left_mileage"),
    Desc("left_mileage_oil", "燃油续航", UnitOfLength.KILOMETERS,
         SensorDeviceClass.DISTANCE, SensorStateClass.MEASUREMENT,
         "mdi:gas-station", None, "main", "04_left_mileage_oil"),
    Desc("oil_level", "油量", PERCENTAGE, None, SensorStateClass.MEASUREMENT,
         "mdi:fuel", None, "main", "05_oil_level"),
    Desc("mileage", "总里程", UnitOfLength.KILOMETERS,
         SensorDeviceClass.DISTANCE, SensorStateClass.TOTAL_INCREASING,
         "mdi:counter", None, "main", "06_mileage"),
    Desc("yesterday_mileage", "昨日里程", UnitOfLength.KILOMETERS,
         SensorDeviceClass.DISTANCE, SensorStateClass.MEASUREMENT,
         "mdi:road-variant", None, "main", "07_yesterday_mileage"),
    Desc("charge_power", "充电功率", UnitOfPower.KILO_WATT,
         SensorDeviceClass.POWER, SensorStateClass.MEASUREMENT,
         "mdi:ev-station", None, "main", "08_charge_power"),
    Desc("interior_temp", "车内温度", UnitOfTemperature.CELSIUS,
         SensorDeviceClass.TEMPERATURE, SensorStateClass.MEASUREMENT,
         "mdi:thermometer", None, "main", "09_interior_temp"),
    Desc("gear", "档位", None, None, None, "mdi:car-shift-pattern",
         None, "main", "10_gear"),
    Desc("key_status", "钥匙状态", None, None, None, "mdi:key",
         None, "main", "11_key_status"),

    # ---- 动力与电池 ----
    Desc("battery_soh", "电池健康度", PERCENTAGE, None,
         SensorStateClass.MEASUREMENT, "mdi:battery-heart-variant",
         None, "battery", "01_battery_soh"),
    Desc("battery_status", "电池状态", None, None, None, "mdi:battery-unknown",
         None, "battery", "02_battery_status"),
    Desc("voltage", "动力电池电压", UnitOfElectricPotential.VOLT,
         SensorDeviceClass.VOLTAGE, SensorStateClass.MEASUREMENT,
         "mdi:flash", None, "battery", "03_voltage"),
    Desc("current", "动力电池电流", UnitOfElectricCurrent.AMPERE,
         SensorDeviceClass.CURRENT, SensorStateClass.MEASUREMENT,
         "mdi:current-ac", None, "battery", "04_current"),
    Desc("obc_current", "充电机电流", UnitOfElectricCurrent.AMPERE,
         SensorDeviceClass.CURRENT, SensorStateClass.MEASUREMENT,
         "mdi:current-dc", None, "battery", "05_obc_current"),
    Desc("low_bat_vol", "小电瓶电压", UnitOfElectricPotential.VOLT,
         SensorDeviceClass.VOLTAGE, SensorStateClass.MEASUREMENT,
         "mdi:car-battery", None, "battery", "06_low_bat_vol"),
    Desc("battery_temp_avg", "电池平均温度", UnitOfTemperature.CELSIUS,
         SensorDeviceClass.TEMPERATURE, SensorStateClass.MEASUREMENT,
         "mdi:thermometer", None, "battery", "07_temp_avg"),
    Desc("battery_temp_min", "电池最低温度", UnitOfTemperature.CELSIUS,
         SensorDeviceClass.TEMPERATURE, SensorStateClass.MEASUREMENT,
         "mdi:thermometer-low", None, "battery", "08_temp_min"),
    Desc("battery_temp_max", "电池最高温度", UnitOfTemperature.CELSIUS,
         SensorDeviceClass.TEMPERATURE, SensorStateClass.MEASUREMENT,
         "mdi:thermometer-high", None, "battery", "09_temp_max"),
    Desc("hybrid_mileage", "混动里程", UnitOfLength.KILOMETERS,
         SensorDeviceClass.DISTANCE, SensorStateClass.TOTAL_INCREASING,
         "mdi:car-electric", None, "battery", "10_hybrid_mileage"),
    Desc("avg_fuel", "平均能耗", None, None, SensorStateClass.MEASUREMENT,
         "mdi:gauge", None, "battery", "11_avg_fuel"),
    Desc("car_owner_day", "在用车天数", None, None, SensorStateClass.TOTAL,
         "mdi:calendar-check", None, "battery", "12_car_owner_day"),
    Desc("energy_kind", "动力类型", None, None, None, "mdi:car-electric",
         None, "battery", "13_energy_kind"),
    Desc("left_charge_time", "剩余充电时间", UnitOfTime.MINUTES,
         SensorDeviceClass.DURATION, SensorStateClass.MEASUREMENT,
         "mdi:timer-sand", None, "battery", "14_left_charge_time"),

    # ---- 自检诊断 ----
    Desc("battery_score", "电池评分", None, None, None, "mdi:battery-heart",
         DIAG, "diagnostic", "01_battery_score"),
    Desc("engine_score", "动力评分", None, None, None, "mdi:engine",
         DIAG, "diagnostic", "02_engine_score"),
    Desc("cdu_state", "CDU 状态", None, None, None, "mdi:eye",
         DIAG, "diagnostic", "03_cdu_state"),
    Desc("collect_time", "数据采集时间", None, None, None, "mdi:clock-outline",
         DIAG, "diagnostic", "04_collect_time"),
    # 登录账号取自集成配置（api.mobile），不走车况报文；密码不在任何实体中展示
    Desc("account", "登录账号", None, None, None, "mdi:account",
         DIAG, "diagnostic", "05_account"),
    # MQTT 推送链路诊断：计数与最近推送时间，取自协调器内存态，不走轮询报文
    Desc("mqtt_push_count", "推送条数", None, None, SensorStateClass.TOTAL_INCREASING,
         "mdi:message-multiple", DIAG, "diagnostic", "06_mqtt_push_count"),
    Desc("mqtt_last_push", "最近推送时间", None, SensorDeviceClass.TIMESTAMP, None,
         "mdi:clock-check-mark", DIAG, "diagnostic", "07_mqtt_last_push"),

    # ---- 轮胎系统：左前 / 右前 / 左后 / 右后 ----
    Desc("tire_temp", "当前测温胎温", UnitOfTemperature.CELSIUS,
         SensorDeviceClass.TEMPERATURE, SensorStateClass.MEASUREMENT,
         "mdi:tire", None, "tire", "00_tire_temp"),
    Desc("tire_pressure_lf", "左前胎压", UnitOfPressure.BAR,
         SensorDeviceClass.PRESSURE, SensorStateClass.MEASUREMENT,
         "mdi:car-tire-alert", None, "tire", "01_pressure_lf"),
    Desc("tire_temp_lf", "左前胎温", UnitOfTemperature.CELSIUS,
         SensorDeviceClass.TEMPERATURE, SensorStateClass.MEASUREMENT,
         "mdi:tire", None, "tire", "01_temp_lf"),
    Desc("tire_pressure_rf", "右前胎压", UnitOfPressure.BAR,
         SensorDeviceClass.PRESSURE, SensorStateClass.MEASUREMENT,
         "mdi:car-tire-alert", None, "tire", "02_pressure_rf"),
    Desc("tire_temp_rf", "右前胎温", UnitOfTemperature.CELSIUS,
         SensorDeviceClass.TEMPERATURE, SensorStateClass.MEASUREMENT,
         "mdi:tire", None, "tire", "02_temp_rf"),
    Desc("tire_pressure_lr", "左后胎压", UnitOfPressure.BAR,
         SensorDeviceClass.PRESSURE, SensorStateClass.MEASUREMENT,
         "mdi:car-tire-alert", None, "tire", "03_pressure_lr"),
    Desc("tire_temp_lr", "左后胎温", UnitOfTemperature.CELSIUS,
         SensorDeviceClass.TEMPERATURE, SensorStateClass.MEASUREMENT,
         "mdi:tire", None, "tire", "03_temp_lr"),
    Desc("tire_pressure_rr", "右后胎压", UnitOfPressure.BAR,
         SensorDeviceClass.PRESSURE, SensorStateClass.MEASUREMENT,
         "mdi:car-tire-alert", None, "tire", "04_pressure_rr"),
    Desc("tire_temp_rr", "右后胎温", UnitOfTemperature.CELSIUS,
         SensorDeviceClass.TEMPERATURE, SensorStateClass.MEASUREMENT,
         "mdi:tire", None, "tire", "04_temp_rr"),

    # ---- 车窗系统：开度 ----
    Desc("window1_degree", "左前车窗开度", PERCENTAGE, None,
         SensorStateClass.MEASUREMENT, "mdi:car-door", None, "window", "01_degree"),
    Desc("window2_degree", "右前车窗开度", PERCENTAGE, None,
         SensorStateClass.MEASUREMENT, "mdi:car-door", None, "window", "02_degree"),
    Desc("window3_degree", "左后车窗开度", PERCENTAGE, None,
         SensorStateClass.MEASUREMENT, "mdi:car-door", None, "window", "03_degree"),
    Desc("window4_degree", "右后车窗开度", PERCENTAGE, None,
         SensorStateClass.MEASUREMENT, "mdi:car-door", None, "window", "04_degree"),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator: WulingCoordinator = hass.data[const.DOMAIN][entry.entry_id]
    entities = [WulingSensor(coordinator, d) for d in SENSORS]
    _LOGGER.debug("传感器平台挂载 %d 个实体：%s", len(entities),
                  [e.entity_id for e in entities])
    async_add_entities(entities)


class WulingSensor(WulingEntity, SensorEntity):
    def __init__(self, coordinator: WulingCoordinator, desc: Desc) -> None:
        super().__init__(coordinator, desc.group)
        self.desc = desc
        self._attr_name = desc.name
        self._attr_native_unit_of_measurement = desc.unit
        self._attr_device_class = desc.device_class
        self._attr_state_class = desc.state_class
        self._attr_icon = desc.icon
        self._attr_entity_category = desc.category
        self._attr_unique_id = f"{self._vin}_{desc.key}"
        if desc.obj_id:
            self.assign_entity_id("sensor", desc.obj_id)

    @property
    def native_value(self):
        # 登录账号取自集成配置，不依赖轮询报文
        if self.desc.key == "account":
            return self.coordinator.api.mobile
        # MQTT 推送计数 / 最近推送时间取自协调器内存态
        if self.desc.key == "mqtt_push_count":
            return self.coordinator.mqtt_push_count
        if self.desc.key == "mqtt_last_push":
            return self.coordinator.mqtt_last_push
        return self.get(self.desc.key)
