"""传感器平台：电池 / 续航 / 里程 / 温度 / 充电 / 胎压 / 诊断 / 档位等。

新增数值类实体时：先在 coordinator.decode 里补解码字段，再在下方 SENSORS 登记一条 Desc。
``group`` 只用于归类与图标，不拼进实体 ID；所有实体仍挂同一台主设备，
实体 ID = ``{平台}.{vin}_{key}``，key 为平台内唯一的语义名。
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
from .entity import WulingEntity, entity_visible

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


SENSORS: tuple[Desc, ...] = (
    # ---- 主设备：重要总览状态 ----
    Desc("battery", "电量", PERCENTAGE, SensorDeviceClass.BATTERY,
         SensorStateClass.MEASUREMENT, "mdi:battery", None, "main"),
    Desc("left_battery_power", "剩余电量", UnitOfEnergy.KILO_WATT_HOUR,
         None, SensorStateClass.MEASUREMENT,
         "mdi:battery-charging", None, "main"),
    Desc("left_mileage", "纯电续航", UnitOfLength.KILOMETERS,
         SensorDeviceClass.DISTANCE, SensorStateClass.MEASUREMENT,
         "mdi:lightning-bolt", None, "main"),
    Desc("left_mileage_oil", "燃油续航", UnitOfLength.KILOMETERS,
         SensorDeviceClass.DISTANCE, SensorStateClass.MEASUREMENT,
         "mdi:gas-station", None, "main"),
    Desc("oil_level", "油量", PERCENTAGE, None, SensorStateClass.MEASUREMENT,
         "mdi:fuel", None, "main"),
    Desc("mileage", "总里程", UnitOfLength.KILOMETERS,
         SensorDeviceClass.DISTANCE, SensorStateClass.TOTAL_INCREASING,
         "mdi:counter", None, "main"),
    Desc("yesterday_mileage", "昨日里程", UnitOfLength.KILOMETERS,
         SensorDeviceClass.DISTANCE, SensorStateClass.MEASUREMENT,
         "mdi:road-variant", None, "main"),
    Desc("charge_power", "充电功率", UnitOfPower.KILO_WATT,
         SensorDeviceClass.POWER, SensorStateClass.MEASUREMENT,
         "mdi:ev-station", None, "main"),
    Desc("interior_temp", "车内温度", UnitOfTemperature.CELSIUS,
         SensorDeviceClass.TEMPERATURE, SensorStateClass.MEASUREMENT,
         "mdi:thermometer", None, "main"),
    Desc("gear", "档位", None, None, None, "mdi:car-shift-pattern",
         None, "main"),
    Desc("key_status", "钥匙状态", None, None, None, "mdi:key",
         None, "main"),

    # ---- 动力与电池 ----
    Desc("battery_soh", "电池健康度", PERCENTAGE, None,
         SensorStateClass.MEASUREMENT, "mdi:battery-heart-variant",
         None, "battery"),
    Desc("battery_status", "电池状态", None, None, None, "mdi:battery-unknown",
         None, "battery"),
    Desc("battery_voltage", "动力电池电压", UnitOfElectricPotential.VOLT,
         SensorDeviceClass.VOLTAGE, SensorStateClass.MEASUREMENT,
         "mdi:flash", None, "battery"),
    Desc("battery_current", "动力电池电流", UnitOfElectricCurrent.AMPERE,
         SensorDeviceClass.CURRENT, SensorStateClass.MEASUREMENT,
         "mdi:current-ac", None, "battery"),
    Desc("charger_current", "充电机电流", UnitOfElectricCurrent.AMPERE,
         SensorDeviceClass.CURRENT, SensorStateClass.MEASUREMENT,
         "mdi:current-dc", None, "battery"),
    Desc("small_battery_voltage", "小电瓶电压", UnitOfElectricPotential.VOLT,
         SensorDeviceClass.VOLTAGE, SensorStateClass.MEASUREMENT,
         "mdi:car-battery", None, "battery"),
    Desc("battery_temp_avg", "电池平均温度", UnitOfTemperature.CELSIUS,
         SensorDeviceClass.TEMPERATURE, SensorStateClass.MEASUREMENT,
         "mdi:thermometer", None, "battery"),
    Desc("battery_temp_min", "电池最低温度", UnitOfTemperature.CELSIUS,
         SensorDeviceClass.TEMPERATURE, SensorStateClass.MEASUREMENT,
         "mdi:thermometer-low", None, "battery"),
    Desc("battery_temp_max", "电池最高温度", UnitOfTemperature.CELSIUS,
         SensorDeviceClass.TEMPERATURE, SensorStateClass.MEASUREMENT,
         "mdi:thermometer-high", None, "battery"),
    Desc("hybrid_mileage", "混动里程", UnitOfLength.KILOMETERS,
         SensorDeviceClass.DISTANCE, SensorStateClass.TOTAL_INCREASING,
         "mdi:car-electric", None, "battery"),
    Desc("avg_fuel", "平均能耗", None, None, SensorStateClass.MEASUREMENT,
         "mdi:gauge", None, "battery"),
    Desc("car_owner_day", "在用车天数", None, None, SensorStateClass.TOTAL,
         "mdi:calendar-check", None, "battery"),
    Desc("energy_kind", "动力类型", None, None, None, "mdi:car-electric",
         None, "battery"),
    Desc("left_charge_time", "剩余充电时间", UnitOfTime.MINUTES,
         SensorDeviceClass.DURATION, SensorStateClass.MEASUREMENT,
         "mdi:timer-sand", None, "battery"),

    # ---- 自检诊断 ----
    Desc("battery_score", "电池评分", None, None, None, "mdi:battery-heart",
         DIAG, "diagnostic"),
    Desc("engine_score", "动力评分", None, None, None, "mdi:engine",
         DIAG, "diagnostic"),
    Desc("cdu_state", "CDU 状态", None, None, None, "mdi:eye",
         DIAG, "diagnostic"),
    Desc("collect_time", "数据采集时间", None, None, None, "mdi:clock-outline",
         DIAG, "diagnostic"),
    # 登录账号取自集成配置（api.mobile），不走车况报文；密码不在任何实体中展示
    Desc("account", "登录账号", None, None, None, "mdi:account",
         DIAG, "diagnostic"),
    # MQTT 推送链路诊断：计数与最近推送时间，取自协调器内存态，不走轮询报文
    Desc("mqtt_push_count", "推送条数", None, None, SensorStateClass.TOTAL_INCREASING,
         "mdi:message-multiple", DIAG, "diagnostic"),
    Desc("mqtt_last_push", "最近推送时间", None, SensorDeviceClass.TIMESTAMP, None,
         "mdi:clock-check-mark", DIAG, "diagnostic"),

    # ---- 轮胎系统：左前 / 右前 / 左后 / 右后 ----
    Desc("tire_temp", "当前测温胎温", UnitOfTemperature.CELSIUS,
         SensorDeviceClass.TEMPERATURE, SensorStateClass.MEASUREMENT,
         "mdi:tire", None, "tire"),
    Desc("tire_pressure_lf", "左前胎压", UnitOfPressure.BAR,
         SensorDeviceClass.PRESSURE, SensorStateClass.MEASUREMENT,
         "mdi:car-tire-alert", None, "tire"),
    Desc("tire_temp_lf", "左前胎温", UnitOfTemperature.CELSIUS,
         SensorDeviceClass.TEMPERATURE, SensorStateClass.MEASUREMENT,
         "mdi:tire", None, "tire"),
    Desc("tire_pressure_rf", "右前胎压", UnitOfPressure.BAR,
         SensorDeviceClass.PRESSURE, SensorStateClass.MEASUREMENT,
         "mdi:car-tire-alert", None, "tire"),
    Desc("tire_temp_rf", "右前胎温", UnitOfTemperature.CELSIUS,
         SensorDeviceClass.TEMPERATURE, SensorStateClass.MEASUREMENT,
         "mdi:tire", None, "tire"),
    Desc("tire_pressure_lr", "左后胎压", UnitOfPressure.BAR,
         SensorDeviceClass.PRESSURE, SensorStateClass.MEASUREMENT,
         "mdi:car-tire-alert", None, "tire"),
    Desc("tire_temp_lr", "左后胎温", UnitOfTemperature.CELSIUS,
         SensorDeviceClass.TEMPERATURE, SensorStateClass.MEASUREMENT,
         "mdi:tire", None, "tire"),
    Desc("tire_pressure_rr", "右后胎压", UnitOfPressure.BAR,
         SensorDeviceClass.PRESSURE, SensorStateClass.MEASUREMENT,
         "mdi:car-tire-alert", None, "tire"),
    Desc("tire_temp_rr", "右后胎温", UnitOfTemperature.CELSIUS,
         SensorDeviceClass.TEMPERATURE, SensorStateClass.MEASUREMENT,
         "mdi:tire", None, "tire"),

    # ---- 车窗系统：开度 ----
    Desc("window1_degree", "左前车窗开度", PERCENTAGE, None,
         SensorStateClass.MEASUREMENT, "mdi:car-door", None, "window"),
    Desc("window2_degree", "右前车窗开度", PERCENTAGE, None,
         SensorStateClass.MEASUREMENT, "mdi:car-door", None, "window"),
    Desc("window3_degree", "左后车窗开度", PERCENTAGE, None,
         SensorStateClass.MEASUREMENT, "mdi:car-door", None, "window"),
    Desc("window4_degree", "右后车窗开度", PERCENTAGE, None,
         SensorStateClass.MEASUREMENT, "mdi:car-door", None, "window"),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator: WulingCoordinator = hass.data[const.DOMAIN][entry.entry_id]
    pt = coordinator.powertrain
    descs = [d for d in SENSORS if entity_visible(d.key, pt)]
    entities = [WulingSensor(coordinator, d) for d in descs]
    _LOGGER.debug("传感器平台挂载 %d 个实体（动力类型=%s）：%s", len(entities), pt,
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
        self.assign_entity_id("sensor", desc.key)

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
