"""车辆位置实体。坐标为 0,0 时视为没有定位，不标到几内亚湾。"""
from __future__ import annotations

from homeassistant.components.device_tracker import SourceType, TrackerEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import const
from .coordinator import WulingCoordinator
from .entity import WulingEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator: WulingCoordinator = hass.data[const.DOMAIN][entry.entry_id]
    async_add_entities([WulingTracker(coordinator)])


class WulingTracker(WulingEntity, TrackerEntity):
    _attr_name = "车辆位置"
    _attr_icon = "mdi:car"

    def __init__(self, coordinator: WulingCoordinator) -> None:
        super().__init__(coordinator, "main")
        self._attr_unique_id = f"{self._vin}_location"
        self.assign_entity_id("device_tracker", "00_location")

    @property
    def source_type(self) -> SourceType:
        return SourceType.GPS

    @property
    def latitude(self) -> float | None:
        return self.get("latitude")

    @property
    def longitude(self) -> float | None:
        return self.get("longitude")

    @property
    def location_name(self) -> str | None:
        """高德逆地理得到的中文地址；未配置 key 时为空。"""
        return self.get("address") or None

    @property
    def extra_state_attributes(self):
        return {
            "collect_time": self.get("collect_time"),
            "plate": self.get("plate"),
            "color": self.get("color"),
            "car_type": self.get("car_type"),
        }

    @property
    def entity_picture(self) -> str | None:
        """车厂下发的车辆图片 URL；没有时用 mdi:car 图标兜底。"""
        return self.get("car_image") or None
