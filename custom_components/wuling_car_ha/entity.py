"""实体基类：共享设备信息、字段读取与分组。

实体按用途挂到不同子设备下，避免一个设备里电池、灯光、胎压、诊断全部混在一起：

- ``main``：主设备（车辆名），放电量、续航、里程、位置等重要总览信息；
- ``control``：远程车控，门锁 / 空调 / 车窗总控 / 尾门 / 寻车 / 刷新 / 上电授权；
- ``door``：车门系统，四门开闭与门锁、尾门；
- ``window``：车窗系统，四窗开闭与开度；
- ``light``：灯光系统；
- ``tire``：轮胎系统；
- ``battery``：动力与电池；
- ``diagnostic``：自检诊断与档案标识。

实体 ID 在平台内全局唯一，因此 ``obj_id`` 前会再带上所属分组后缀，
避免车门 / 车窗等同平台不同分组的序号撞车。设备页默认按名称排序，
方位类实体的名称序号（左前 1、右前 2、左后 3、右后 4）由各平台登记。
"""
from __future__ import annotations

from typing import Any

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import const
from .coordinator import WulingCoordinator

# 子设备分组名 → 后缀标识 / 中文显示名
# 显示名带两位序号前缀，固定设备页排列顺序：主设备 → 远程车控 → 动力与电池 →
# 车门 → 车窗 → 灯光 → 轮胎 → 自检诊断；后缀只用于实体 ID，不随序号变化。
GROUPS: dict[str, tuple[str, str]] = {
    "main": ("", "车辆"),
    "control": ("control", "02 远程车控"),
    "battery": ("battery", "03 动力与电池"),
    "door": ("door", "04 车门系统"),
    "window": ("window", "05 车窗系统"),
    "light": ("light", "06 灯光系统"),
    "tire": ("tire", "07 轮胎系统"),
    "diagnostic": ("diagnostic", "08 自检诊断"),
}


class WulingEntity(CoordinatorEntity[WulingCoordinator]):
    _attr_has_entity_name = True

    def __init__(self, coordinator: WulingCoordinator, group: str = "main") -> None:
        super().__init__(coordinator)
        self._group = group
        info = coordinator.data or {}
        self._vin = info.get("vin") or "unknown"
        car_name = info.get("car_name") or "五菱车控"
        model = info.get("car_type") or "车辆"

        suffix, label = GROUPS.get(group, GROUPS["main"])
        if suffix:
            identifiers = {(const.DOMAIN, f"{self._vin}_{suffix}")}
            device_name = f"{car_name}-{label}"
            via = (const.DOMAIN, self._vin)
        else:
            identifiers = {(const.DOMAIN, self._vin)}
            device_name = car_name
            via = None

        self._attr_device_info = DeviceInfo(
            identifiers=identifiers,
            manufacturer=const.MANUFACTURER,
            model=model,
            name=device_name,
            serial_number=self._vin,
            via_device=via,
        )

    def assign_entity_id(self, platform: str, obj_id: str) -> None:
        """显式指定实体 ID；分组后缀保证平台内 ID 全局唯一，不跨组撞车。"""
        suffix, _ = GROUPS.get(self._group, GROUPS["main"])
        prefix = f"{suffix}_" if suffix else ""
        self.entity_id = f"{platform}.{self._vin.lower()}_{prefix}{obj_id}"

    @property
    def data(self) -> dict[str, Any]:
        return self.coordinator.data or {}

    def get(self, key: str, default=None):
        return self.data.get(key, default)
