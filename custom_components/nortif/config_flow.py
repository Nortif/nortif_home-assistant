"""Set up Nortif from the UI with a personal API token."""

from __future__ import annotations

import logging
from collections.abc import Mapping
from http import HTTPStatus
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .api import NortifApiError, NortifClient
from .const import CONF_STATIONS, CONF_TOKEN, DOMAIN, TOKENS_PAGE

_LOGGER = logging.getLogger(__name__)

TOKEN_SCHEMA = vol.Schema(
    {vol.Required(CONF_TOKEN): TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD, autocomplete="off"))}
)


def user_agent() -> str:
    """User-Agent of the integration's requests."""
    return "nortif-home-assistant"


async def check_token(hass: HomeAssistant, token: str) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Answer the token's owner and stations, or raise NortifApiError."""
    client = NortifClient(async_get_clientsession(hass), token, user_agent=user_agent())
    return await client.me(), await client.stations()


def error_key(err: NortifApiError) -> str:
    """The translation key of a failed token check."""
    if err.status in (HTTPStatus.UNAUTHORIZED, HTTPStatus.FORBIDDEN):
        return "invalid_auth"
    if err.status == 0 or err.status >= HTTPStatus.INTERNAL_SERVER_ERROR:
        return "cannot_connect"
    if err.status == HTTPStatus.TOO_MANY_REQUESTS:
        return "rate_limited"
    return "unknown"


def check_failed(err: NortifApiError) -> str:
    """The translation key of a failed token check; logs why Nortif Control could not answer (never the token)."""
    key = error_key(err)
    if key in ("cannot_connect", "unknown"):
        detail = f"HTTP {err.status}" if err.status else "no answer"
        if err.request_id:
            detail += f", request {err.request_id}"
        _LOGGER.warning("Checking the Nortif token failed: %s (%s)", err, detail)
    return key


def station_options(stations: list[dict[str, Any]]) -> list[SelectOptionDict]:
    """Stations as select options: name and callsign."""
    options: list[SelectOptionDict] = []
    for s in stations:
        name = str(s.get("name") or s.get("callsign") or s["id"])
        callsign = s.get("callsign")
        label = f"{name} ({callsign})" if callsign and callsign != name else name
        options.append(SelectOptionDict(value=str(s["id"]), label=label))
    return options


def stations_elsewhere(hass: HomeAssistant, entry_id: str | None = None) -> set[str]:
    """Stations another config entry (another token) already shows: a station appears once."""
    return {
        station
        for entry in hass.config_entries.async_entries(DOMAIN)
        if entry.entry_id != entry_id
        for station in entry.data.get(CONF_STATIONS, [])
    }


def stations_schema(stations: list[dict[str, Any]], default: list[str]) -> vol.Schema:
    """A multi-select of the stations."""
    return vol.Schema(
        {
            vol.Required(CONF_STATIONS, default=default): SelectSelector(
                SelectSelectorConfig(options=station_options(stations), multiple=True, mode=SelectSelectorMode.LIST)
            )
        }
    )


class NortifConfigFlow(ConfigFlow, domain=DOMAIN):
    """Token, then stations; re-authentication when the token stops working."""

    VERSION = 1

    def __init__(self) -> None:
        """Start with nothing checked."""
        self._token: str | None = None
        self._me: dict[str, Any] = {}
        self._stations: list[dict[str, Any]] = []

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Ask for the API token."""
        errors: dict[str, str] = {}
        if user_input is not None:
            token = user_input[CONF_TOKEN].strip()
            self._async_abort_entries_match({CONF_TOKEN: token})
            try:
                self._me, self._stations = await check_token(self.hass, token)
            except NortifApiError as err:
                errors["base"] = check_failed(err)
            else:
                taken = stations_elsewhere(self.hass)
                free = [s for s in self._stations if str(s["id"]) not in taken]
                if not self._stations:
                    errors["base"] = "no_stations"
                elif not free:
                    errors["base"] = "stations_configured"
                else:
                    self._stations = free
                    self._token = token
                    return await self.async_step_stations()
        return self.async_show_form(
            step_id="user",
            data_schema=TOKEN_SCHEMA,
            errors=errors,
            description_placeholders={"tokens_page": TOKENS_PAGE},
        )

    async def async_step_stations(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Choose the stations to add."""
        errors: dict[str, str] = {}
        if user_input is not None:
            chosen = [s for s in user_input[CONF_STATIONS] if any(st["id"] == s for st in self._stations)]
            if chosen:
                name = str(self._me.get("name") or "Nortif")
                callsign = self._me.get("callsign")
                title = f"{name} ({callsign})" if callsign else name
                return self.async_create_entry(title=title, data={CONF_TOKEN: self._token, CONF_STATIONS: chosen})
            errors["base"] = "no_station_chosen"
        return self.async_show_form(
            step_id="stations",
            data_schema=stations_schema(self._stations, [str(s["id"]) for s in self._stations]),
            errors=errors,
        )

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        """The token stopped working."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Ask for a new token."""
        errors: dict[str, str] = {}
        entry = self._get_reauth_entry()
        if user_input is not None:
            token = user_input[CONF_TOKEN].strip()
            try:
                _me, stations = await check_token(self.hass, token)
            except NortifApiError as err:
                errors["base"] = check_failed(err)
            else:
                ids = {str(s["id"]) for s in stations}
                if not ids.intersection(entry.data.get(CONF_STATIONS, [])):
                    errors["base"] = "no_stations"
                else:
                    return self.async_update_reload_and_abort(entry, data_updates={CONF_TOKEN: token})
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=TOKEN_SCHEMA,
            errors=errors,
            description_placeholders={"name": entry.title, "tokens_page": TOKENS_PAGE},
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> NortifOptionsFlow:
        """Change the stations later."""
        return NortifOptionsFlow()


class NortifOptionsFlow(OptionsFlow):
    """Choose the stations again."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """List the token's stations."""
        errors: dict[str, str] = {}
        try:
            _me, stations = await check_token(self.hass, self.config_entry.data[CONF_TOKEN])
        except NortifApiError as err:
            return self.async_abort(reason=check_failed(err))
        taken = stations_elsewhere(self.hass, self.config_entry.entry_id)
        stations = [s for s in stations if str(s["id"]) not in taken]
        if user_input is not None:
            chosen = [s for s in user_input[CONF_STATIONS] if any(st["id"] == s for st in stations)]
            if chosen:
                self.hass.config_entries.async_update_entry(
                    self.config_entry, data={**self.config_entry.data, CONF_STATIONS: chosen}
                )
                return self.async_create_entry(data={})
            errors["base"] = "no_station_chosen"
        current = [s for s in self.config_entry.data.get(CONF_STATIONS, []) if any(st["id"] == s for st in stations)]
        return self.async_show_form(step_id="init", data_schema=stations_schema(stations, current), errors=errors)
