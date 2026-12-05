"""传感器平台：电池 / 续航 / 里程 / 温度 / 充电 / 胎压 / 诊断 / 档位等。

新增数值类实体时：先在 coordinator.decode 里补解码字段，再在下方 SENSORS 登记一条 Desc。
"""
from __future__ import annotations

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


SENSORS: tuple[Desc, ...] = (
    # ---- 电池 ----
    Desc("battery", "电量", PERCENTAGE, SensorDeviceClass.BATTERY,
         SensorStateClass.MEASUREMENT, "mdi:battery"),
    Desc("battery_soh", "电池健康度", PERCENTAGE, None,
         SensorStateClass.MEASUREMENT, "mdi:battery-heart-variant", DIAG),
    Desc("battery_status", "电池状态", None, None, None, "mdi:battery-unknown", DIAG),
    Desc("left_battery_power", "剩余电量", UnitOfEnergy.KILO_WATT_HOUR,
         SensorDeviceClass.ENERGY, SensorStateClass.MEASUREMENT, "mdi:battery-charging"),
    Desc("voltage", "动力电池电压", UnitOfElectricPotential.VOLT,
         SensorDeviceClass.VOLTAGE, SensorStateClass.MEASUREMENT, "mdi:flash", DIAG),
    Desc("current", "动力电池电流", UnitOfElectricCurrent.AMPERE,
         SensorDeviceClass.CURRENT, SensorStateClass.MEASUREMENT, "mdi:current-ac", DIAG),
    Desc("obc_current", "充电机电流", UnitOfElectricCurrent.AMPERE,
         SensorDeviceClass.CURRENT, SensorStateClass.MEASUREMENT, "mdi:current-dc", DIAG),
    Desc("low_bat_vol", "小电瓶电压", UnitOfElectricPotential.VOLT,
         SensorDeviceClass.VOLTAGE, SensorStateClass.MEASUREMENT, "mdi:car-battery", DIAG),
    Desc("battery_temp_avg", "电池平均温度", UnitOfTemperature.CELSIUS,
         SensorDeviceClass.TEMPERATURE, SensorStateClass.MEASUREMENT,
         "mdi:thermometer", DIAG),
    Desc("battery_temp_min", "电池最低温度", UnitOfTemperature.CELSIUS,
         SensorDeviceClass.TEMPERATURE, SensorStateClass.MEASUREMENT,
         "mdi:thermometer-low", DIAG),
    Desc("battery_temp_max", "电池最高温度", UnitOfTemperature.CELSIUS,
         SensorDeviceClass.TEMPERATURE, SensorStateClass.MEASUREMENT,
         "mdi:thermometer-high", DIAG),
    # ---- 续航 / 里程 ----
    Desc("left_mileage", "纯电续航", UnitOfLength.KILOMETERS,
         SensorDeviceClass.DISTANCE, SensorStateClass.MEASUREMENT, "mdi:lightning-bolt"),
    Desc("left_mileage_oil", "燃油续航", UnitOfLength.KILOMETERS,
         SensorDeviceClass.DISTANCE, SensorStateClass.MEASUREMENT, "mdi:gas-station"),
    Desc("oil_level", "油量", PERCENTAGE, None, SensorStateClass.MEASUREMENT, "mdi:fuel"),
    Desc("mileage", "总里程", UnitOfLength.KILOMETERS,
         SensorDeviceClass.DISTANCE, SensorStateClass.TOTAL_INCREASING, "mdi:counter"),
    Desc("hybrid_mileage", "混动里程", UnitOfLength.KILOMETERS,
         SensorDeviceClass.DISTANCE, SensorStateClass.TOTAL_INCREASING, "mdi:car-electric"),
    Desc("avg_fuel", "平均能耗", None, None, SensorStateClass.MEASUREMENT,
         "mdi:gauge", DIAG),
    Desc("car_owner_day", "在用车天数", None, None, SensorStateClass.TOTAL,
         "mdi:calendar-check", DIAG),
    Desc("yesterday_mileage", "昨日里程", UnitOfLength.KILOMETERS,
         SensorDeviceClass.DISTANCE, SensorStateClass.MEASUREMENT, "mdi:road-variant"),
    # ---- 温度 / 空调 ----
    Desc("interior_temp", "车内温度", UnitOfTemperature.CELSIUS,
         SensorDeviceClass.TEMPERATURE, SensorStateClass.MEASUREMENT, "mdi:thermometer"),
    Desc("ac_target_temp", "空调目标温度", UnitOfTemperature.CELSIUS,
         SensorDeviceClass.TEMPERATURE, SensorStateClass.MEASUREMENT,
         "mdi:thermometer-lines", DIAG),
    Desc("ac_current_temp", "空调当前温度", UnitOfTemperature.CELSIUS,
         SensorDeviceClass.TEMPERATURE, SensorStateClass.MEASUREMENT,
         "mdi:thermometer", DIAG),
    # ---- 充电 ----
    Desc("charge_power", "充电功率", UnitOfPower.KILO_WATT,
         SensorDeviceClass.POWER, SensorStateClass.MEASUREMENT, "mdi:ev-station"),
    Desc("left_charge_time", "剩余充电时间", UnitOfTime.MINUTES,
         SensorDeviceClass.DURATION, SensorStateClass.MEASUREMENT, "mdi:timer-sand"),
    # ---- 胎压 ----
    Desc("tire_pressure_lf", "胎压 左前", UnitOfPressure.BAR,
         SensorDeviceClass.PRESSURE, SensorStateClass.MEASUREMENT,
         "mdi:car-tire-alert", DIAG),
    Desc("tire_pressure_rf", "胎压 右前", UnitOfPressure.BAR,
         SensorDeviceClass.PRESSURE, SensorStateClass.MEASUREMENT,
         "mdi:car-tire-alert", DIAG),
    Desc("tire_pressure_lr", "胎压 左后", UnitOfPressure.BAR,
         SensorDeviceClass.PRESSURE, SensorStateClass.MEASUREMENT,
         "mdi:car-tire-alert", DIAG),
    Desc("tire_pressure_rr", "胎压 右后", UnitOfPressure.BAR,
         SensorDeviceClass.PRESSURE, SensorStateClass.MEASUREMENT,
         "mdi:car-tire-alert", DIAG),
    Desc("tire_temp", "轮胎温度", UnitOfTemperature.CELSIUS,
         SensorDeviceClass.TEMPERATURE, SensorStateClass.MEASUREMENT,
         "mdi:thermometer", DIAG),
    Desc("tire_temp_lf", "胎温 左前", UnitOfTemperature.CELSIUS,
         SensorDeviceClass.TEMPERATURE, SensorStateClass.MEASUREMENT,
         "mdi:tire", DIAG),
    Desc("tire_temp_rf", "胎温 右前", UnitOfTemperature.CELSIUS,
         SensorDeviceClass.TEMPERATURE, SensorStateClass.MEASUREMENT,
         "mdi:tire", DIAG),
    Desc("tire_temp_lr", "胎温 左后", UnitOfTemperature.CELSIUS,
         SensorDeviceClass.TEMPERATURE, SensorStateClass.MEASUREMENT,
         "mdi:tire", DIAG),
    Desc("tire_temp_rr", "胎温 右后", UnitOfTemperature.CELSIUS,
         SensorDeviceClass.TEMPERATURE, SensorStateClass.MEASUREMENT,
         "mdi:tire", DIAG),
    # ---- 车窗开度 ----
    Desc("window1_degree", "左前车窗开度", PERCENTAGE, None,
         SensorStateClass.MEASUREMENT, "mdi:car-door", DIAG),
    Desc("window2_degree", "右前车窗开度", PERCENTAGE, None,
         SensorStateClass.MEASUREMENT, "mdi:car-door", DIAG),
    Desc("window3_degree", "左后车窗开度", PERCENTAGE, None,
         SensorStateClass.MEASUREMENT, "mdi:car-door", DIAG),
    Desc("window4_degree", "右后车窗开度", PERCENTAGE, None,
         SensorStateClass.MEASUREMENT, "mdi:car-door", DIAG),
    # ---- 诊断评分 / 状态 ----
    Desc("battery_score", "电池评分", None, None, None, "mdi:battery-heart", DIAG),
    Desc("engine_score", "动力评分", None, None, None, "mdi:engine", DIAG),
    Desc("cdu_state", "CDU 状态", None, None, None, "mdi:eye", DIAG),
    # ---- 其他 ----
    Desc("gear", "档位", None, None, None, "mdi:car-shift-pattern"),
    Desc("key_status", "钥匙状态", None, None, None, "mdi:key"),
    Desc("energy_kind", "动力类型", None, None, None, "mdi:car-electric", DIAG),
    Desc("collect_time", "数据采集时间", None, None, None, "mdi:clock-outline", DIAG),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator: WulingCoordinator = hass.data[const.DOMAIN][entry.entry_id]
    async_add_entities(WulingSensor(coordinator, d) for d in SENSORS)


class WulingSensor(WulingEntity, SensorEntity):
    def __init__(self, coordinator: WulingCoordinator, desc: Desc) -> None:
        super().__init__(coordinator)
        self.desc = desc
        self._attr_name = desc.name
        self._attr_native_unit_of_measurement = desc.unit
        self._attr_device_class = desc.device_class
        self._attr_state_class = desc.state_class
        self._attr_icon = desc.icon
        self._attr_entity_category = desc.category
        self._attr_unique_id = f"{self._vin}_{desc.key}"

    @property
    def native_value(self):
        return self.get(self.desc.key)
