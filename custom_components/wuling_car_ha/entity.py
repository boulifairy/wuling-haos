"""实体基类：共享设备信息与字段读取。

所有实体统一挂在主设备（车辆）下，不再建功能子设备；分组后缀只用于保证
实体 ID 平台内唯一，不出现在设备显示名里。方位类实体的名称用纯方位词
（左前 / 右前 / 左后 / 右后），不带编号数字。
"""
from __future__ import annotations

from typing import Any

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import const
from .coordinator import WulingCoordinator

# 分组 → 实体 ID 后缀标识（仅用于 ID 唯一性，不参与设备命名）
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
        self._group = group
        info = coordinator.data or {}
        self._vin = info.get("vin") or "unknown"
        car_name = info.get("car_name") or "五菱车控"
        model = info.get("car_type") or "车辆"

        # 全部实体挂同一台主设备；分组后缀只保留给实体 ID 使用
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
