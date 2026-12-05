"""实体基类：共享设备信息、字段读取与分组。

实体按用途挂到不同子设备下，避免一个设备里电池、灯光、胎压、诊断全部混在一起：

- ``main``：主设备（车辆名），放电量、续航、里程、位置、车控等重要信息；
- ``door_window``：门窗系统；
- ``light``：灯光系统；
- ``tire``：轮胎系统；
- ``diagnostic``：诊断与状态类实体。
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
    "door_window": ("door_window", "门窗系统"),
    "light": ("light", "灯光系统"),
    "tire": ("tire", "轮胎系统"),
    "diagnostic": ("diagnostic", "诊断与状态"),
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

    @property
    def data(self) -> dict[str, Any]:
        return self.coordinator.data or {}

    def get(self, key: str, default=None):
        return self.data.get(key, default)
