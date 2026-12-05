"""协调器：轮询 REST 车况，挂载 MQTT 推送通道，并把原始报文解码成实体字典。

数据来源：
- 主车况 `queryDefaultCarStatus`：按配置间隔轮询（默认 60 秒）。
- 诊断 / 胎压 / 昨日里程：低频接口，默认每 10 分钟刷一次，失败不影响主数据。
- MQTT：收到车辆推送后触发一次刷新，缩短状态延迟；推送本身只做触发，
  实体状态仍以 REST 解码结果为准，避免按未确认的推送 schema 猜字段。

解码后字典的 key 即各平台实体订阅的字段名；新增实体时先在这里补解码，
再到 sensor.py / binary_sensor.py 等平台文件里登记。
"""
from __future__ import annotations

import logging
import math
import time
from datetime import datetime, timedelta
from typing import Any

import requests

from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from . import const
from .api import AuthError, CannotConnect, WulingAPI, WulingError
from .mqtt import WulingMqttClient

_LOGGER = logging.getLogger(__name__)


def _f(v: Any) -> float | None:
    if v is None or v == "":
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _i(v: Any) -> int | None:
    f = _f(v)
    return int(f) if f is not None else None


class WulingCoordinator(DataUpdateCoordinator[dict]):
    def __init__(self, hass: HomeAssistant, api: WulingAPI,
                 interval: int, enable_mqtt: bool, amap_key: str = "") -> None:
        super().__init__(
            hass, _LOGGER, name=const.DOMAIN,
            update_interval=timedelta(seconds=interval), always_update=False,
        )
        self.api = api
        self.enable_mqtt = enable_mqtt
        self.amap_key = amap_key.strip()
        self._mqtt: WulingMqttClient | None = None
        self._last_slow = datetime.min
        self._slow: dict[str, Any] = {}
        # 地址逆地理缓存：避免每次轮询都调高德接口消耗配额
        self._address_cache: dict[str, Any] = {
            "address": "", "lng": None, "lat": None, "ts": 0.0,
        }

    # ---------------- 生命周期 ----------------

    async def async_setup_mqtt(self) -> None:
        """首次刷新拿到 VIN 后启动 MQTT；失败仅记日志，不影响轮询。"""
        if not self.enable_mqtt or self._mqtt is not None:
            return
        try:
            self._mqtt = WulingMqttClient(self.api, self._handle_push)
            await self.hass.async_add_executor_job(self._mqtt.start)
        except Exception as err:  # MQTT 凭据 / 连接失败都不应阻断集成
            _LOGGER.warning("MQTT 启动失败，退回纯轮询：%s", err)
            self._mqtt = None

    async def async_shutdown(self) -> None:
        if self._mqtt is not None:
            await self.hass.async_add_executor_job(self._mqtt.stop)
            self._mqtt = None

    @callback
    def _handle_push(self, topic: str, payload: dict[str, Any]) -> None:
        """MQTT 消息回调（paho 线程）：记录报文后异步触发一次刷新。"""
        _LOGGER.debug("收到 MQTT 推送 [%s]：%s", topic, payload)
        self.hass.async_create_task(self.async_request_refresh())

    # ---------------- 数据拉取 ----------------

    def _fetch(self) -> dict:
        """在线程池里跑：主车况 + 低频接口，然后解码。"""
        main = self.api.get_status()
        now = datetime.now()
        if now - self._last_slow >= timedelta(minutes=const.SLOW_INTERVAL_MINUTES):
            for key, fn in (
                ("check", self.api.get_check),
                ("tire", self.api.get_tire),
            ):
                try:
                    self._slow[key] = fn()
                except (WulingError, CannotConnect) as err:
                    _LOGGER.debug("低频接口 %s 失败（不影响主数据）：%s", key, err)
            try:
                self._slow["yesterday"] = self.api.get_yesterday_mileage()
            except (WulingError, CannotConnect) as err:
                _LOGGER.debug("昨日里程接口失败：%s", err)
            self._last_slow = now

        decoded = self.decode(main)
        _LOGGER.debug("车况原始报文：%s", main.get("status"))
        _LOGGER.debug("诊断原始报文：%s", self._slow.get("check"))
        _LOGGER.debug("胎压原始报文：%s", self._slow.get("tire"))
        return decoded

    async def _async_update_data(self) -> dict:
        try:
            return await self.hass.async_add_executor_job(self._fetch)
        except AuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except (CannotConnect, WulingError) as err:
            raise UpdateFailed(str(err)) from err

    # ---------------- 报文解码 ----------------

    def decode(self, main: dict) -> dict[str, Any]:
        info = main.get("info") or {}
        st = main.get("status") or {}
        check = self._slow.get("check") or {}
        tire = self._slow.get("tire") or {}
        d: dict[str, Any] = {}

        # 车辆档案
        d["vin"] = info.get("vin") or ""
        d["car_name"] = info.get("carName") or "五菱汽车"
        d["car_type"] = f"{info.get('carTypeName', '')} {info.get('model', '')}".strip()
        d["plate"] = info.get("carPlate") or ""
        d["color"] = info.get("colorName") or ""
        d["car_image"] = info.get("image") or info.get("carImage") or ""
        d["collect_time"] = st.get("collectTime") or ""

        # 电池：SOH 优先 batSOH，缺失时回退 batHealth
        d["battery"] = _f(st.get("batterySoc"))
        d["battery_soh"] = (
            _f(st.get("batSOH")) if st.get("batSOH") not in (None, "")
            else _f(st.get("batHealth"))
        )
        d["battery_status"] = st.get("batteryStatus")
        d["left_battery_power"] = _f(st.get("leftBatteryPower"))
        d["voltage"] = _f(st.get("voltage"))
        d["current"] = _f(st.get("current"))
        d["obc_current"] = _f(st.get("obcOtpCur"))
        d["low_bat_vol"] = _f(st.get("lowBatVol"))
        d["battery_temp_avg"] = _f(st.get("batAvgTemp"))
        d["battery_temp_min"] = _f(st.get("batMinTemp"))
        d["battery_temp_max"] = _f(st.get("batMaxTemp"))

        # 续航 / 里程
        d["left_mileage"] = _f(st.get("leftMileage"))
        d["left_mileage_oil"] = _f(st.get("oilLeftMileage"))
        d["oil_level"] = _f(st.get("leftFuel"))
        d["mileage"] = _f(st.get("mileage"))
        d["hybrid_mileage"] = _f(st.get("hybridMileage"))
        d["avg_fuel"] = _f(st.get("avgFuel"))
        d["car_owner_day"] = _i(info.get("carOwnerDay"))
        yesterday = self._slow.get("yesterday")
        d["yesterday_mileage"] = (
            _f(yesterday) if yesterday is not None else _f(st.get("yesterMileage"))
        )

        # 充电：charging=是否在充；vecChrgingSts=充电枪是否插好（与参考项目字段对齐）
        d["charging"] = _i(st.get("charging")) == 1
        d["plugged"] = _i(st.get("vecChrgingSts")) == 1
        d["vec_charge_sts"] = (
            _i(st.get("vecChargeSts")) == 1
            if st.get("vecChargeSts") is not None else None
        )
        d["left_charge_time"] = _f(st.get("leftChargeTime"))
        d["charge_power"] = self._estimate_charge_power(st)

        # 门 / 窗 / 尾门。锁定字段统一约定：0=已锁、1=未锁
        # （主锁 doorLockStatus、分门锁 door{i}LockStatus、尾门锁 tailDoorLockStatus 语义一致）。
        d["door_lock"] = _i(st.get("doorLockStatus"))
        d["door_lock_raw"] = st.get("doorLockStatus")
        d["ac_status"] = _i(st.get("acStatus"))
        d["door_any_open"] = _i(st.get("doorOpenStatus")) == 1
        d["trunk_open"] = _i(st.get("tailDoorOpenStatus")) == 1
        d["trunk_locked"] = None
        for i in range(1, 5):
            d[f"door{i}_open"] = _i(st.get(f"door{i}OpenStatus")) == 1
            door_lock_raw = st.get(f"door{i}LockStatus")
            d[f"door{i}_locked"] = (
                _i(door_lock_raw) == 0 if door_lock_raw is not None else None
            )
            d[f"door{i}_lock_raw"] = door_lock_raw
            d[f"window{i}_open"] = _i(st.get(f"window{i}Status")) == 1
            d[f"window{i}_degree"] = _f(st.get(f"window{i}OpenDegree"))
        trunk_lock_raw = st.get("tailDoorLockStatus")
        if trunk_lock_raw is not None:
            d["trunk_locked"] = _i(trunk_lock_raw) == 0
        d["trunk_lock_raw"] = trunk_lock_raw
        d["window_any_open"] = any(d.get(f"window{i}_open") for i in range(1, 5))

        # 温度 / 空调
        d["interior_temp"] = _f(st.get("interiorTemperature"))
        d["ac_target_temp"] = _f(st.get("accCntTemp"))
        # 车内当前温度以 interiorTemperature 为准；invActTemp 为逆变器/电机温度，不并入空调面板
        d["ac_current_temp"] = _f(st.get("interiorTemperature"))

        # 档位 / 钥匙 / 动力 / 哨兵
        d["gear"] = {"10": "P", "12": "D", "13": "N", "14": "R"}.get(
            str(st.get("autoGearStatus") or ""), None)
        d["key_status"] = {"0": "无钥匙", "1": "已连接", "2": "已启动"}.get(
            str(st.get("keyStatus") or ""), None)
        d["energy_kind"] = {
            1: "纯电", 2: "混动", 3: "插混", 4: "插混", 5: "氢燃料"
        }.get(_i(info.get("physicsEngine")), "未知")
        d["sentry_mode"] = (
            _i(st.get("sentryModeStatus")) == 1
            if st.get("sentryModeStatus") is not None else None
        )

        # 灯光（1=开启）
        d["light_front_fog"] = str(st.get("frontFogLight")) == "1"
        d["light_left_turn"] = str(st.get("leftTurnLight")) == "1"
        d["light_right_turn"] = str(st.get("rightTurnLight")) == "1"
        d["light_position"] = str(st.get("positionLight")) == "1"
        d["light_dip_head"] = str(st.get("dipHeadLight")) == "1"
        d["light_low_beam"] = str(st.get("lowBeamLight")) == "1"

        # 胎压（>100 视为 kPa，转 bar）
        tire_positions = ("lf", "rf", "lr", "rr")
        tire_stat_map = {
            "lf": "lfTirPrStat", "rf": "rfTirPrStat",
            "lr": "lrTirPrStat", "rr": "rrTirPrStat",
        }
        tire_press_map = {
            "lf": "lfTirPrsVal", "rf": "rfTirPrVal",
            "lr": "lrTirPrVal", "rr": "rrTirPrVal",
        }
        for pos in tire_positions:
            v = _f(tire.get(tire_press_map[pos]))
            if v is not None and v > 100:
                v = round(v / 100, 2)
            d[f"tire_pressure_{pos}"] = v
            stat = tire.get(tire_stat_map[pos])
            d[f"tire_status_{pos}"] = None if stat is None else str(stat) == "1"

        # 胎温：接口只回传当前测温轮位（locTirTemp 0=左前 1=右前 2=左后 3=右后）和温度 tirTemp，
        # 把温度落到对应轮位上，其余轮位保持 None。
        tire_temp_val = _f(tire.get("tirTemp"))
        tire_pos = _i(tire.get("locTirTemp"))
        for idx, pos in enumerate(tire_positions):
            d[f"tire_temp_{pos}"] = tire_temp_val if tire_pos == idx else None
        d["tire_temp"] = tire_temp_val

        # 诊断：1=正常，0=异常；无数据保持 None，不假装「正常」
        diag_ok = (
            "engine_power_ok", "engine_temp_ok", "abs_ok",
            "power_steering_ok", "battery_check_ok", "battery_temp_ok",
        )
        if check:
            d["engine_power_ok"] = _i(check.get("enginePow")) in (None, 1)
            d["engine_temp_ok"] = _i(check.get("engineTemp")) in (None, 1)
            d["abs_ok"] = _i(check.get("absio")) in (None, 0)
            d["power_steering_ok"] = _i(check.get("pwrStrIo")) in (None, 0)
            d["battery_check_ok"] = _i(check.get("batVol")) in (None, 1)
            d["battery_temp_ok"] = _i(check.get("batTemp")) in (None, 1)
            d["battery_score"] = check.get("batScore")
            d["engine_score"] = check.get("engineScore")
            d["cdu_state"] = check.get("cduState")
        else:
            for key in diag_ok:
                d[key] = None
            d["battery_score"] = d["engine_score"] = d["cdu_state"] = None

        # 车辆档案扩展标识（统一转成布尔或 None）
        for flag in (
            "has_more_car", "finish_bind", "is_auth_identity",
            "support_mqtt", "support_hybrid_mileage", "support_auto_air",
        ):
            raw = info.get(flag)
            d[flag] = None if raw is None else str(raw) in ("1", "true", "True", "yes", "Y")

        # 位置：0,0 视为没有定位
        lat, lon = _f(st.get("latitude")), _f(st.get("longitude"))
        d["latitude"] = lat if lat and abs(lat) > 0.0001 else None
        d["longitude"] = lon if lon and abs(lon) > 0.0001 else None
        d["address"] = self._resolve_address(d["longitude"], d["latitude"])

        return d

    @staticmethod
    def _estimate_charge_power(st: dict) -> float | None:
        """优先用下发的充电功率；缺省时用电压×电流估算，避开服务端占位值。"""
        power = _f(st.get("chargePower"))
        if power and power > 0:
            return power
        v, c = _f(st.get("voltage")), _f(st.get("current"))
        if not v or not c:
            return None
        v, c = abs(v), abs(c)
        # 340~360V 且 45~55A 是服务端默认占位值，不能拿来估算
        if 340 <= v <= 360 and 45 <= c <= 55:
            return None
        return round(v * c / 1000, 2)

    # ---------------- 地址逆地理（可选高德 key） ----------------

    def _resolve_address(self, lng: float | None, lat: float | None) -> str | None:
        """坐标转中文地址。未配置高德 key、无坐标或接口失败时返回缓存/None。"""
        if lng is None or lat is None:
            return self._address_cache["address"] or None

        cache = self._address_cache
        same_place = (
            cache["lng"] is not None and cache["lat"] is not None
            and abs(cache["lng"] - lng) < 1e-4 and abs(cache["lat"] - lat) < 1e-4
        )
        if same_place and time.time() - cache["ts"] < const.AMAP_CACHE_SECONDS:
            return cache["address"] or None

        if not self.amap_key:
            return None

        try:
            gcj_lng, gcj_lat = self._wgs2gcj(lng, lat)
            resp = requests.get(
                const.AMAP_REGEO_URL,
                params={
                    "key": self.amap_key,
                    "location": f"{gcj_lng:.6f},{gcj_lat:.6f}",
                    "output": "json",
                    "extensions": "base",
                },
                timeout=10,
            )
            result = resp.json()
            if str(result.get("status")) != "1":
                _LOGGER.debug("高德逆地理失败：%s", result.get("info"))
                return cache["address"] or None
            address = (result.get("regeocode") or {}).get("formatted_address") or ""
        except (requests.RequestException, ValueError) as err:
            _LOGGER.debug("高德逆地理请求异常：%s", err)
            return cache["address"] or None

        cache.update({"address": address, "lng": lng, "lat": lat, "ts": time.time()})
        return address or None

    @staticmethod
    def _wgs2gcj(lng: float, lat: float) -> tuple[float, float]:
        """WGS84 坐标转 GCJ02（高德/腾讯地图坐标系）。境外坐标原样返回。"""
        def out_of_china(x: float, y: float) -> bool:
            return x < 72.004 or x > 137.8347 or y < 0.8293 or y > 55.8271

        def t_lat(x: float, y: float) -> float:
            ret = -100.0 + 2.0 * x + 3.0 * y + 0.2 * y * y + 0.1 * x * y + 0.2 * math.sqrt(abs(x))
            ret += (20.0 * math.sin(6.0 * x * math.pi) + 20.0 * math.sin(2.0 * x * math.pi)) * 2.0 / 3.0
            ret += (20.0 * math.sin(y * math.pi) + 40.0 * math.sin(y / 3.0 * math.pi)) * 2.0 / 3.0
            ret += (160.0 * math.sin(y / 12.0 * math.pi) + 320 * math.sin(y * math.pi / 30.0)) * 2.0 / 3.0
            return ret

        def t_lng(x: float, y: float) -> float:
            ret = 300.0 + x + 2.0 * y + 0.1 * x * x + 0.1 * x * y + 0.1 * math.sqrt(abs(x))
            ret += (20.0 * math.sin(6.0 * x * math.pi) + 20.0 * math.sin(2.0 * x * math.pi)) * 2.0 / 3.0
            ret += (20.0 * math.sin(x * math.pi) + 40.0 * math.sin(x / 3.0 * math.pi)) * 2.0 / 3.0
            ret += (150.0 * math.sin(x / 12.0 * math.pi) + 300.0 * math.sin(x / 30.0 * math.pi)) * 2.0 / 3.0
            return ret

        if out_of_china(lng, lat):
            return lng, lat
        d_lat = t_lat(lng - 105.0, lat - 35.0)
        d_lng = t_lng(lng - 105.0, lat - 35.0)
        rad_lat = lat / 180.0 * math.pi
        magic = 1 - 0.006693421622965943 * (rad_lat * rad_lat)
        sqrt_magic = math.sqrt(magic)
        d_lat = (d_lat * 180.0) / ((6378137 * (1 - 0.006693421622965943)) / (magic * sqrt_magic) * math.pi)
        d_lng = (d_lng * 180.0) / (6378137 / sqrt_magic * math.pi)
        return lng + d_lng, lat + d_lat

    @property
    def vin(self) -> str:
        return (self.data or {}).get("vin") or self.api.vin
