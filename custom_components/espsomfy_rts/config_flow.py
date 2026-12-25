"""Config flow for ESPSomfy RTS."""

from __future__ import annotations

from collections.abc import Mapping
import logging
from typing import Any
from urllib.parse import urlparse

import aiohttp
import voluptuous as vol

from homeassistant import config_entries
from homeassistant.const import (
    CONF_HOST,
    CONF_NAME,
    CONF_PASSWORD,
    CONF_PIN,
    CONF_USERNAME,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.selector import (
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)
from homeassistant.util.network import is_host_valid

from .const import (
    CONF_CONTROL_MODE,
    CONF_IDENTITY_KEY,
    CONF_INTERFACE,
    CONF_INTERFACE_MODE,
    CONTROL_MODE_ALWAYS,
    CONTROL_MODE_FOLLOW_STATUS,
    DEFAULT_CONTROL_MODE,
    DEFAULT_INTERFACE_MODE,
    DOMAIN,
    INTERFACE_MODE_AUTO,
    INTERFACE_MODE_MANUAL,
)
from .controller import (
    DiscoveryError,
    ESPSomfyAPI,
    ESPSomfyController,
    InvalidHost,
    LoginError,
)
from .network_bind import (
    adapter_choices,
    fallback_system_interfaces,
    parse_interface_selection,
)

_LOGGER = logging.getLogger(__name__)

# Newer HA moved these; keep working back to the HACS minimum (2024.6).
try:
    from homeassistant.config_entries import ConfigFlowResult
except ImportError:  # HA < 2024.4
    from homeassistant.data_entry_flow import FlowResult as ConfigFlowResult
try:
    from homeassistant.helpers.service_info.zeroconf import ZeroconfServiceInfo
except ImportError:  # HA < 2025.1
    from homeassistant.components.zeroconf import ZeroconfServiceInfo
try:
    from homeassistant.helpers.service_info.ssdp import SsdpServiceInfo
except ImportError:  # HA < 2025.1
    from homeassistant.components.ssdp import SsdpServiceInfo

# The ConfigFlow is only accessed when first setting up the integration.  This simply
# collects the initial data from the user to determine whether the integration can
# be installed.
class ConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Configuration flow for ESPSomfyController."""

    VERSION = 1

    def __init__(self) -> None:
        """Initialize."""
        self.controller: ESPSomfyController
        self.server_id = None
        self.host = None
        self._discovered_name = ""
        self._discovered_model = ""
        self._discovered_interface: str | None = None

    async def _async_show_setup_form(
        self,
        user_input: dict[str, Any] | None = None,
        errors: dict[str, Any] | None = None,
    ) -> ConfigFlowResult:
        """Show the setup form to the user."""
        host = user_input.get(CONF_HOST, self.host) if user_input else ""
        selected_iface = (
            user_input.get(CONF_INTERFACE)
            if user_input and user_input.get(CONF_INTERFACE) != INTERFACE_MODE_AUTO
            else None
        )
        interface_options = await _async_interface_options(
            self.hass, current_manual=selected_iface
        )
        return self.async_show_form(
            step_id="user",
            data_schema=_get_data_schema(
                self.hass,
                data=user_input,
                host=host,
                interface_options=interface_options,
                is_user_input=user_input is not None,
            ),
            errors=errors,
        )

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle the flow initialized by the user."""

        errors = {}
        if user_input is not None:
            api: ESPSomfyAPI | None = None
            try:
                if not is_host_valid(user_input.get(CONF_HOST, "")):
                    raise InvalidHost
                try:
                    iface_mode, manual_iface = parse_interface_selection(
                        user_input.get(CONF_INTERFACE)
                    )
                except (TypeError, ValueError):
                    errors[CONF_INTERFACE] = "invalid_interface"
                    return await self._async_show_setup_form(
                        user_input=user_input, errors=errors
                    )
                self.host = user_input.get(CONF_HOST, "")
                probe_data: dict[str, Any] = {
                    CONF_HOST: self.host,
                    CONF_USERNAME: user_input.get(CONF_USERNAME, ""),
                    CONF_PASSWORD: user_input.get(CONF_PASSWORD, ""),
                    CONF_PIN: user_input.get(CONF_PIN, ""),
                    CONF_INTERFACE_MODE: iface_mode,
                }
                if manual_iface:
                    probe_data[CONF_INTERFACE] = manual_iface
                api = ESPSomfyAPI(self.hass, 0, probe_data)
                await api.discover()
                await self.async_set_unique_id(f"espsomfy_{api.server_id}")
                resolved_iface = (
                    manual_iface
                    if iface_mode == INTERFACE_MODE_MANUAL
                    else api.interface
                )
                updates: dict[str, Any] = {
                    CONF_HOST: self.host,
                    CONF_INTERFACE_MODE: iface_mode,
                }
                if resolved_iface:
                    updates[CONF_INTERFACE] = resolved_iface
                self._abort_if_unique_id_configured(updates=updates)
                await api.login(
                    {
                        "username": user_input.get(CONF_USERNAME, ""),
                        "password": user_input.get(CONF_PASSWORD, ""),
                        "pin": user_input.get(CONF_PIN, ""),
                    }
                )
                entry_data: dict[str, Any] = {
                    CONF_HOST: self.host,
                    CONF_USERNAME: user_input.get(CONF_USERNAME, ""),
                    CONF_PASSWORD: user_input.get(CONF_PASSWORD, ""),
                    CONF_PIN: user_input.get(CONF_PIN, ""),
                    CONF_INTERFACE_MODE: iface_mode,
                }
                if resolved_iface:
                    entry_data[CONF_INTERFACE] = resolved_iface
                return self.async_create_entry(
                    title=api.deviceName,
                    description=f"ESPSomfy RTS {api.server_id}",
                    data=entry_data,
                    options={CONF_CONTROL_MODE: DEFAULT_CONTROL_MODE},
                )
            except InvalidHost:
                errors[CONF_HOST] = "wrong_host"
            except (ConnectionError, aiohttp.ClientError, TimeoutError, OSError) as err:
                # aiohttp errors are not ConnectionError subclasses; without
                # these an unreachable host showed "Unknown error".
                _LOGGER.debug(
                    "ESPSomfy RTS connection failed for %s: %s",
                    user_input.get(CONF_HOST, ""),
                    err,
                )
                errors["base"] = "cannot_connect"
            except (DiscoveryError, KeyError, ValueError):
                # Not an ESPSomfy device: bad JSON or missing serverId/model.
                errors[CONF_HOST] = "discovery_error"
            except LoginError as ex:
                errors[ex.args[0]] = ex.args[1]
            finally:
                if api is not None:
                    await api.async_close()
        return await self._async_show_setup_form(user_input=user_input, errors=errors)

    async def async_step_zeroconf(
        self, discovery_info: ZeroconfServiceInfo
    ) -> ConfigFlowResult:
        """Handle zeroconf discovery."""
        return await self._async_handle_discovery(
            host=discovery_info.host,
            server_id=discovery_info.properties.get("serverId", ""),
            name=discovery_info.hostname,
            model=discovery_info.properties.get("model", ""),
        )

    async def async_step_ssdp(
        self, discovery_info: SsdpServiceInfo
    ) -> ConfigFlowResult:
        """Handle SSDP discovery (declared in the manifest).

        SSDP carries no serverId, so ask the device for it.
        """
        host = urlparse(discovery_info.ssdp_location or "").hostname
        if not host:
            return self.async_abort(reason="no_devices_found")
        api = ESPSomfyAPI(self.hass, 0, {CONF_HOST: host})
        try:
            await api.discover()
        except (
            DiscoveryError,
            aiohttp.ClientError,
            TimeoutError,
            OSError,
            KeyError,
            ValueError,
        ):
            return self.async_abort(reason="no_devices_found")
        finally:
            await api.async_close()
        return await self._async_handle_discovery(
            host=host,
            server_id=api.server_id or "",
            name=api.deviceName or host,
            model=api.model or "",
            interface=api.interface,
        )

    async def _async_handle_discovery(
        self,
        host: str,
        server_id: str,
        name: str,
        model: str,
        interface: str | None = None,
    ) -> ConfigFlowResult:
        """Shared zeroconf/SSDP handling: dedupe by serverId, follow host changes."""
        # The server id is the ESP32 chip id; the unique id contains it, so a
        # device that is already configured is never added twice.
        self.server_id = server_id
        self.host = host
        self._discovered_name = name
        self._discovered_model = model
        self._discovered_interface = interface
        if not self.server_id:
            # Without a serverId every such device would share the unique id
            # "espsomfy_" and rewrite each other's host.
            return self.async_abort(reason="no_devices_found")
        await self.async_set_unique_id(f"espsomfy_{self.server_id}")

        # The serverId is broadcast in clear, so anyone on the LAN can announce
        # it. When the hub has a pinned identity key (firmware with protocol v1,
        # docs/plans/device-identity.md), follow the new host only if it proves
        # it holds that key. Hubs without a pinned key follow as before.
        existing = next(
            (
                entry
                for entry in self._async_current_entries(include_ignore=False)
                if entry.unique_id == self.unique_id
            ),
            None,
        )
        pinned_key = existing.data.get(CONF_IDENTITY_KEY) if existing else None
        if (
            existing is not None
            and pinned_key
            and existing.data.get(CONF_HOST) != host
        ):
            existing_mode = existing.data.get(
                CONF_INTERFACE_MODE, DEFAULT_INTERFACE_MODE
            )
            verify_data: dict[str, Any] = {
                CONF_HOST: host,
                CONF_INTERFACE_MODE: existing_mode,
            }
            chosen_iface = (
                existing.data.get(CONF_INTERFACE)
                if existing_mode == INTERFACE_MODE_MANUAL
                else (interface or existing.data.get(CONF_INTERFACE))
            )
            if chosen_iface:
                verify_data[CONF_INTERFACE] = chosen_iface
            verify_api = ESPSomfyAPI(self.hass, 0, verify_data)
            try:
                verified = await verify_api.verify_identity(
                    pinned_key, self.server_id
                )
            finally:
                await verify_api.async_close()
            if not verified:
                _LOGGER.warning(
                    "Ignoring ESPSomfy RTS announcement for %s from %s: the host "
                    "could not prove it is the paired hub",
                    existing.title,
                    host,
                )
                self._abort_if_unique_id_configured()
        updates: dict[str, Any] = {CONF_HOST: host}
        if (
            interface
            and (
                existing is None
                or existing.data.get(CONF_INTERFACE_MODE, DEFAULT_INTERFACE_MODE)
                != INTERFACE_MODE_MANUAL
            )
        ):
            updates[CONF_INTERFACE] = interface
        self._abort_if_unique_id_configured(
            updates=updates, reload_on_update=True
        )
        self.context.update(
            {
                "title_placeholders": {
                    CONF_NAME: name,
                    CONF_HOST: host,
                    "model": model,
                    "configuration_url": f"http://{host}",
                },
            }
        )
        return await self.async_step_zeroconf_confirm()

    async def async_step_zeroconf_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Confirm a discovered hub (zeroconf or SSDP)."""
        if user_input is not None:
            entry_data: dict[str, Any] = {CONF_HOST: self.host}
            if self._discovered_interface:
                entry_data[CONF_INTERFACE] = self._discovered_interface
            return self.async_create_entry(
                title=self._discovered_name,
                data=entry_data,
                options={CONF_CONTROL_MODE: DEFAULT_CONTROL_MODE},
            )

        return self.async_show_form(
            step_id="zeroconf_confirm",
            description_placeholders={
                CONF_NAME: self._discovered_name,
                "model": self._discovered_model,
                "server_id": self.server_id,
            },
        )
    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        """Start re-authentication when the device rejects the stored login."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the current username, password and PIN."""
        entry = self.hass.config_entries.async_get_entry(self.context["entry_id"])
        errors: dict[str, str] = {}
        if user_input is not None and entry is not None:
            creds = {
                CONF_USERNAME: user_input.get(CONF_USERNAME, ""),
                CONF_PASSWORD: user_input.get(CONF_PASSWORD, ""),
                CONF_PIN: user_input.get(CONF_PIN, ""),
            }
            data = {**entry.data, **creds}
            api: ESPSomfyAPI | None = None
            try:
                api = ESPSomfyAPI(self.hass, 0, data)
                await api.discover()
                await api.login(
                    {
                        "username": creds[CONF_USERNAME],
                        "password": creds[CONF_PASSWORD],
                        "pin": creds[CONF_PIN],
                    }
                )
            except (ConnectionError, aiohttp.ClientError, TimeoutError, OSError):
                errors["base"] = "cannot_connect"
            except (DiscoveryError, KeyError, ValueError):
                errors["base"] = "discovery_error"
            except LoginError as ex:
                # The reauth form has no host field: show host errors at the top.
                field = ex.args[0] if ex.args[0] != CONF_HOST else "base"
                errors[field] = ex.args[1]
            else:
                if (
                    data.get(CONF_INTERFACE_MODE, DEFAULT_INTERFACE_MODE)
                    != INTERFACE_MODE_MANUAL
                ):
                    if api.interface:
                        data[CONF_INTERFACE] = api.interface
                    else:
                        data.pop(CONF_INTERFACE, None)
                self.hass.config_entries.async_update_entry(entry, data=data)
                await self.hass.config_entries.async_reload(entry.entry_id)
                return self.async_abort(reason="reauth_successful")
            finally:
                if api is not None:
                    await api.async_close()

        data = entry.data if entry is not None else {}
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema(
                {
                    vol.Optional(
                        CONF_USERNAME,
                        description={"suggested_value": data.get(CONF_USERNAME)},
                    ): str,
                    vol.Optional(CONF_PASSWORD): str,
                    vol.Optional(CONF_PIN): str,
                }
            ),
            description_placeholders={
                CONF_NAME: entry.title if entry is not None else "ESPSomfy RTS"
            },
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: config_entries.ConfigEntry,
    ) -> config_entries.OptionsFlow:
        """Get the options flow for espsomfy_rts."""
        return ESPSomfyOptionsFlowHandler(config_entry)


class ESPSomfyOptionsFlowHandler(config_entries.OptionsFlow):
    """Options flow for espsomfy_rts component."""

    def __init__(self, config_entry: config_entries.ConfigEntry) -> None:
        """Initialize the OptionsFlow."""
        self._config_entry = config_entry
        self._errors: dict[str, Any] = {}
        self._host = (
            config_entry.data.get(CONF_HOST, "")
            if config_entry and config_entry.data
            else ""
        )

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Configure options for espsomfy_rts."""
        errors = {}
        if user_input is not None:
            api: ESPSomfyAPI | None = None
            try:
                if not is_host_valid(user_input[CONF_HOST]):
                    raise InvalidHost
                try:
                    iface_mode, manual_iface = parse_interface_selection(
                        user_input.get(CONF_INTERFACE)
                    )
                except (TypeError, ValueError):
                    errors[CONF_INTERFACE] = "invalid_interface"
                else:
                    probe_data: dict[str, Any] = {
                        CONF_HOST: user_input[CONF_HOST],
                        CONF_USERNAME: user_input.get(CONF_USERNAME, ""),
                        CONF_PASSWORD: user_input.get(CONF_PASSWORD, ""),
                        CONF_PIN: user_input.get(CONF_PIN, ""),
                        CONF_INTERFACE_MODE: iface_mode,
                    }
                    if manual_iface:
                        probe_data[CONF_INTERFACE] = manual_iface
                    api = ESPSomfyAPI(self.hass, 0, probe_data)
                    await api.discover()
                    await api.login(
                        {
                            "username": user_input.get(CONF_USERNAME, ""),
                            "password": user_input.get(CONF_PASSWORD, ""),
                            "pin": user_input.get(CONF_PIN, ""),
                        }
                    )
                    control_mode = user_input.get(
                        CONF_CONTROL_MODE, DEFAULT_CONTROL_MODE
                    )
                    if control_mode not in (
                        CONTROL_MODE_ALWAYS,
                        CONTROL_MODE_FOLLOW_STATUS,
                    ):
                        control_mode = DEFAULT_CONTROL_MODE
                    # Credentials stay in data; behavioral setting in options.
                    options = {CONF_CONTROL_MODE: control_mode}
                    data: dict[str, Any] = {
                        CONF_HOST: user_input[CONF_HOST],
                        CONF_USERNAME: user_input.get(CONF_USERNAME, ""),
                        CONF_PASSWORD: user_input.get(CONF_PASSWORD, ""),
                        CONF_PIN: user_input.get(CONF_PIN, ""),
                        CONF_INTERFACE_MODE: iface_mode,
                    }
                    resolved_iface = (
                        manual_iface
                        if iface_mode == INTERFACE_MODE_MANUAL
                        else api.interface
                    )
                    if resolved_iface:
                        data[CONF_INTERFACE] = resolved_iface
                    # The user chose this host, so trust the key it reports
                    # (e.g. a replaced ESP32). docs/plans/device-identity.md
                    if api.identity_key:
                        data[CONF_IDENTITY_KEY] = api.identity_key
                    self.hass.config_entries.async_update_entry(
                        self._config_entry,
                        title=api.deviceName,
                        data=data,
                        options=options,
                    )
                    return self.async_create_entry(title="", data=options)
            except InvalidHost:
                errors[CONF_HOST] = "wrong_host"
            except (ConnectionError, aiohttp.ClientError, TimeoutError, OSError):
                # aiohttp errors are not ConnectionError subclasses; without
                # these an unreachable host showed "Unknown error".
                errors["base"] = "cannot_connect"
            except (DiscoveryError, KeyError, ValueError):
                # Not an ESPSomfy device: bad JSON or missing serverId/model.
                errors[CONF_HOST] = "discovery_error"
            except LoginError as ex:
                errors[ex.args[0]] = ex.args[1]
            finally:
                if api is not None:
                    await api.async_close()

        form_data = user_input if user_input is not None else self._config_entry.data
        current_manual = _selected_manual_interface(form_data, is_user_input=user_input is not None)
        interface_options = await _async_interface_options(
            self.hass, current_manual=current_manual
        )
        return self.async_show_form(
            step_id="init",
            data_schema=_get_data_schema(
                self.hass,
                data=form_data,
                host=self._host,
                options=self._config_entry.options,
                include_control_mode=True,
                interface_options=interface_options,
                is_user_input=user_input is not None,
            ),
            errors=errors,
        )


def _selected_manual_interface(
    data: Mapping[str, Any] | None, *, is_user_input: bool = False
) -> str | None:
    """Return the manually selected interface name, or None for automatic."""
    if not data:
        return None
    if is_user_input:
        raw = data.get(CONF_INTERFACE)
        return raw if isinstance(raw, str) and raw and raw != INTERFACE_MODE_AUTO else None
    if data.get(CONF_INTERFACE_MODE, DEFAULT_INTERFACE_MODE) == INTERFACE_MODE_MANUAL:
        raw = data.get(CONF_INTERFACE)
        return raw if isinstance(raw, str) and raw else None
    return None


async def _async_interface_options(
    hass: HomeAssistant, current_manual: str | None = None
) -> list[SelectOptionDict]:
    """Build dropdown options for Automatic + each HA network adapter."""
    options: list[SelectOptionDict] = [
        SelectOptionDict(value=INTERFACE_MODE_AUTO, label="Automatic"),
    ]
    seen: set[str] = {INTERFACE_MODE_AUTO}
    try:
        from homeassistant.components import network

        adapters = await network.async_get_adapters(hass)
        choices = adapter_choices(adapters)
    except Exception:  # noqa: BLE001
        choices = []

    if not choices:
        choices = [(name, name) for name in fallback_system_interfaces()]

    for name, label in choices:
        if name not in seen:
            options.append(SelectOptionDict(value=name, label=label))
            seen.add(name)

    if current_manual and current_manual not in seen:
        options.append(SelectOptionDict(value=current_manual, label=current_manual))

    return options


def _get_data_schema(
    hass: HomeAssistant,
    data: Mapping[str, Any] | None = None,
    host: str = "",
    options: Mapping[str, Any] | None = None,
    include_control_mode: bool = False,
    interface_options: list[SelectOptionDict] | None = None,
    is_user_input: bool = False,
) -> vol.Schema:
    """Get a schema with default values."""
    # If tracking home or no config entry is passed in, default value come from Home location
    if data is None or data.get(CONF_HOST, host) == "":
        schema: dict[Any, Any] = {
            vol.Required(CONF_HOST, default=host): str,
            vol.Optional(CONF_USERNAME, description={"suggested_value": ""}): str,
            vol.Optional(CONF_PASSWORD, description={"suggested_value": ""}): str,
            vol.Optional(CONF_PIN, description={"suggested_value": ""}): str,
        }
    else:
        schema = {
            vol.Required(CONF_HOST, default=data.get(CONF_HOST)): str,
            vol.Optional(
                CONF_USERNAME,
                description={"suggested_value": data.get(CONF_USERNAME, None)},
            ): str,
            vol.Optional(
                CONF_PASSWORD,
                description={"suggested_value": data.get(CONF_PASSWORD, None)},
            ): str,
            vol.Optional(
                CONF_PIN,
                description={"suggested_value": data.get(CONF_PIN, None)},
            ): str,
        }

    default_iface = (
        _selected_manual_interface(data, is_user_input=is_user_input)
        or INTERFACE_MODE_AUTO
    )
    schema[vol.Required(CONF_INTERFACE, default=default_iface)] = SelectSelector(
        SelectSelectorConfig(
            options=interface_options
            or [SelectOptionDict(value=INTERFACE_MODE_AUTO, label="Automatic")],
            mode=SelectSelectorMode.DROPDOWN,
            custom_value=True,
            translation_key="interface",
        )
    )

    if include_control_mode:
        current_mode = DEFAULT_CONTROL_MODE
        if options:
            current_mode = options.get(CONF_CONTROL_MODE, current_mode)
        elif data:
            current_mode = data.get(CONF_CONTROL_MODE, current_mode)
        schema[
            vol.Required(CONF_CONTROL_MODE, default=current_mode)
        ] = SelectSelector(
            SelectSelectorConfig(
                options=[CONTROL_MODE_ALWAYS, CONTROL_MODE_FOLLOW_STATUS],
                mode=SelectSelectorMode.DROPDOWN,
                translation_key="control_mode",
            )
        )

    return vol.Schema(schema)
