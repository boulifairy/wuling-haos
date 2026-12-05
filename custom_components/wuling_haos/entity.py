"""实体基类：共享设备信息与字段读取。"""
from __future__ import annotations

from typing import Any

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import const
from .coordinator import WulingCoordinator


class WulingEntity(CoordinatorEntity[WulingCoordinator]):
    _attr_has_entity_name = True

    def __init__(self, coordinator: WulingCoordinator) -> None:
        super().__init__(coordinator)
        info = coordinator.data or {}
        self._vin = info.get("vin") or "unknown"
        self._attr_device_info = DeviceInfo(
            identifiers={(const.DOMAIN, self._vin)},
            manufacturer=const.MANUFACTURER,
            model=info.get("car_type") or "车辆",
            name=info.get("car_name") or "五菱车控",
            serial_number=self._vin,
        )

    @property
    def data(self) -> dict[str, Any]:
        return self.coordinator.data or {}

    def get(self, key: str, default=None):
        return self.data.get(key, default)
