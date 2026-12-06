"""实体基类：共享设备信息与字段读取。

所有实体统一挂在主设备（车辆）下，不再建功能子设备；分组只用于归类与图标，
不拼进实体 ID，也不出现在设备显示名里。方位类实体的名称用纯方位词
（左前 / 右前 / 左后 / 右后），不带编号数字。

实体 ID 里的车辆前缀只取 VIN 前 6 位 + 后 6 位（中段隐藏，保护隐私）；
注册表锚点 unique_id 与设备标识仍保留完整 VIN，不随前缀缩短而变动。
"""
from __future__ import annotations

from typing import Any

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import const
from .coordinator import WulingCoordinator

# 按动力类型挂载实体：纯电（ev）不挂燃油/混动专属实体；
# 混动（hev）两类都保留；车型判不出（unknown）时全部保留，避免误删。
# 注：纯油车的 physicsEngine 码值尚未抓到实测报文，反向隐藏（油车藏电池实体）暂不做。
_FUEL_KEYS = {"left_mileage_oil", "oil_level"}   # 燃油相关：纯电车上长期为 0
_HEV_KEYS = {"hybrid_mileage", "support_hybrid_mileage"}  # 混动里程及其开关：仅混动/插混有意义


def entity_visible(key: str, powertrain: str) -> bool:
    """根据动力大类判断该实体是否挂载到当前车辆。"""
    if powertrain == "ev" and key in (_FUEL_KEYS | _HEV_KEYS):
        return False
    return True


# 分组 → 中文归类名；仅用于界面归类 / 图标参考，不拼进实体 ID，也不参与设备命名。
GROUPS: dict[str, str] = {
    "main": "车辆",
    "control": "远程车控",
    "door": "车门系统",
    "window": "车窗系统",
    "light": "灯光系统",
    "tire": "轮胎系统",
    "battery": "动力与电池",
    "diagnostic": "自检诊断",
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

        # 全部实体挂同一台主设备；设备 identifiers / 序列号用完整 VIN（稳定锚点）
        identifiers = {(const.DOMAIN, self._vin)}

        self._attr_device_info = DeviceInfo(
            identifiers=identifiers,
            manufacturer=const.MANUFACTURER,
            model=model,
            name=car_name,
            serial_number=self._vin,
        )

    def assign_entity_id(self, platform: str, key: str) -> None:
        """实体 ID = ``{平台}.{短VIN前缀}_{语义key}``。

        短前缀 = VIN 前 6 位 + 后 6 位（中段隐藏），对齐 y5000 / shanlan
        参考项目；分组（door/window/light/…）只用于归类、图标与界面排列，
        不拼进 ID，语义 key 在平台内保证唯一。

        注意：这里只缩短出现在 entity_id / 自动化 YAML / 日志里的明文前缀；
        unique_id 与设备 identifiers 仍用完整 VIN 作为稳定锚点，历史数据
        与设备绑定不会因前缀缩短而重建。
        """
        self.entity_id = f"{platform}.{self._vin_sort}_{key}"

    @property
    def _vin_sort(self) -> str:
        """实体 ID 用的短前缀：``前6位_后6位``，中段隐藏。

        标准 VIN 为 17 位；长度不足 12 位时前后会重叠，此时回退完整小写 VIN；
        无 VIN 时回退到集成域名，避免拼出空前缀。
        """
        vin = (self._vin or "").lower()
        if len(vin) >= 12:
            return f"{vin[:6]}_{vin[-6:]}"
        if vin:
            return vin
        return const.DOMAIN

    @property
    def data(self) -> dict[str, Any]:
        return self.coordinator.data or {}

    def get(self, key: str, default=None):
        return self.data.get(key, default)
