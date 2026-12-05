"""配置流：手机号 + 密码登录，选项里可调轮询间隔与 MQTT 开关。

账号体系与五菱 / 宝骏 App 一致，同一账号登录不会把 App 顶下线。
"""
from __future__ import annotations

import logging

import voluptuous as vol

from homeassistant import config_entries
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import HomeAssistant

from . import const
from .api import AuthError, CannotConnect, WulingAPI, WulingError

_LOGGER = logging.getLogger(__name__)

DATA_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_USERNAME): str,      # 手机号
        vol.Required(CONF_PASSWORD): str,
    }
)


async def _validate(hass: HomeAssistant, user_input: dict) -> dict:
    api = WulingAPI(user_input[CONF_USERNAME], user_input[CONF_PASSWORD])
    return await hass.async_add_executor_job(api.get_status)


class WulingConfigFlow(config_entries.ConfigFlow, domain=const.DOMAIN):
    VERSION = 1

    @staticmethod
    def async_get_options_flow(config_entry):
        return WulingOptionsFlow()

    async def async_step_user(self, user_input=None):
        errors: dict[str, str] = {}
        if user_input is not None:
            try:
                data = await _validate(self.hass, user_input)
            except AuthError:
                errors["base"] = "invalid_auth"
            except CannotConnect:
                errors["base"] = "cannot_connect"
            except WulingError as err:
                _LOGGER.warning("添加车辆失败：%s", err)
                errors["base"] = "cannot_connect"
            else:
                info = data.get("info") or {}
                vin = info.get("vin") or user_input[CONF_USERNAME]
                await self.async_set_unique_id(vin)
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title=info.get("carName") or info.get("carTypeName") or "五菱车控",
                    data=user_input,
                )
        return self.async_show_form(step_id="user", data_schema=DATA_SCHEMA, errors=errors)

    async def async_step_reauth(self, entry_data):
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input=None):
        errors: dict[str, str] = {}
        entry = self.hass.config_entries.async_get_entry(self.context["entry_id"])
        if user_input is not None:
            try:
                await _validate(self.hass, user_input)
            except AuthError:
                errors["base"] = "invalid_auth"
            except (CannotConnect, WulingError):
                errors["base"] = "cannot_connect"
            else:
                self.hass.config_entries.async_update_entry(entry, data=user_input)
                await self.hass.config_entries.async_reload(entry.entry_id)
                return self.async_abort(reason="reauth_successful")
        return self.async_show_form(
            step_id="reauth_confirm", data_schema=DATA_SCHEMA, errors=errors,
        )


class WulingOptionsFlow(config_entries.OptionsFlow):
    async def async_step_init(self, user_input=None):
        if user_input is not None:
            return self.async_create_entry(title="", data=user_input)

        options = self.config_entry.options
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Optional(
                        const.CONF_SCAN_INTERVAL,
                        default=options.get(const.CONF_SCAN_INTERVAL, const.DEFAULT_SCAN_INTERVAL),
                    ): vol.All(int, vol.Range(min=30, max=3600)),
                    vol.Optional(
                        const.CONF_ENABLE_MQTT,
                        default=options.get(const.CONF_ENABLE_MQTT, True),
                    ): bool,
                    vol.Optional(
                        const.CONF_AMAP_KEY,
                        default=options.get(const.CONF_AMAP_KEY, ""),
                    ): str,
                }
            ),
        )
