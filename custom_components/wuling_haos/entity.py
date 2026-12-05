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

设备页内同类实体默认按实体 ID 排序，因此各平台在登记时用 ``obj_id``
带方位序号（左前 1、右前 2、左后 3、右后 4），保证固定排列顺序。
"""
from __future__ import annotations

from typing import Any

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import const
from .coordinator import WulingCoordinator

# 子设备分组名 → 后缀标识 / 中文显示名
GROUPS: dict[str, tuple[str, str]] = {
    "main": ("", "车辆"),
    "control": ("control", "远程车控"),
    "door": ("door", "车门系统"),
    "window": ("window", "车窗系统"),
    "light": ("light", "灯光系统"),
    "tire": ("tire", "轮胎系统"),
    "battery": ("battery", "动力与电池"),
    "diagnostic": ("diagnostic", "自检诊断"),
}


class WulingEntity(CoordinatorEntity[WulingCoordinator]):
    _attr_has_entity_name = True

    def __init__(self, coordinator: WulingCoordinator, group: str = "main") -> None:
        super().__init__(coordinator)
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
        """按平台 + 有序对象 ID 显式指定实体 ID，固定设备页排列顺序。"""
        self.entity_id = f"{platform}.{self._vin.lower()}_{obj_id}"

    @property
    def data(self) -> dict[str, Any]:
        return self.coordinator.data or {}

    def get(self, key: str, default=None):
        return self.data.get(key, default)
