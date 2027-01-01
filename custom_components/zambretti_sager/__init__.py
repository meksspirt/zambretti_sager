"""Zambretti & Sager Weather Forecaster integration for Home Assistant."""

from __future__ import annotations

import logging

from homeassistant.components import websocket_api
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, ServiceCall, ServiceResponse, SupportsResponse
from homeassistant.helpers import config_validation as cv
import voluptuous as vol

from .const import DOMAIN, URL_BASE, VERSION
from .coordinator import ZambrettiConfigEntry, async_create_coordinator
from .frontend import JSModuleRegistration

_LOGGER = logging.getLogger(__name__)

SERVICE_RESET_CALIBRATION = "reset_calibration"
SERVICE_RESET_SCHEMA = vol.Schema({vol.Optional("entry_id"): cv.string})
SERVICE_EXPORT_LEDGER = "export_ledger"
SERVICE_EXPORT_LEDGER_SCHEMA = vol.Schema(
    {
        vol.Optional("entry_id"): cv.string,
        vol.Optional("format", default="json"): vol.In(["json", "csv"]),
    }
)
SERVICE_GET_SYNOPTIC_SUMMARY = "get_synoptic_summary"
SERVICE_SYNOPTIC_SCHEMA = vol.Schema({vol.Optional("entry_id"): cv.string})

PLATFORMS: list[Platform] = [
    Platform.SENSOR,
    Platform.BINARY_SENSOR,
    Platform.WEATHER,
]

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


# ── WebSocket: version endpoint ───────────────────────────────────────────


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/version"})
@websocket_api.async_response
async def _ws_get_version(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict,
) -> None:
    """Return the integration version to the frontend via WebSocket."""
    connection.send_result(msg["id"], {"version": VERSION})


# ── async_setup ───────────────────────────────────────────────────────────


async def _async_setup_frontend(hass: HomeAssistant) -> None:
    """Register the custom Lovelace card resource and static path."""
    hass_data = getattr(hass, "data", None)
    if isinstance(hass_data, dict):
        domain_data = hass_data.setdefault(DOMAIN, {})
        if domain_data.get("_frontend_registered"):
            return
    else:
        domain_data = None

    try:
        registrar = JSModuleRegistration(hass)
        await registrar.async_register()
        if domain_data is not None:
            domain_data["_frontend_registered"] = True
    except Exception as err:  # noqa: BLE001
        _LOGGER.error(
            "Failed to register Zambretti card resource: %s. "
            "Add manually: Settings → Dashboards → Resources → "
            "%s/zambretti-weather-card.js (JavaScript module)",
            err,
            URL_BASE,
        )


async def _async_reset_calibration(hass: HomeAssistant, call: ServiceCall) -> None:
    """Handle the zambretti_sager.reset_calibration service call."""
    target_entry_id: str | None = call.data.get("entry_id")
    entries = hass.config_entries.async_entries(DOMAIN)
    for entry in entries:
        if target_entry_id and entry.entry_id != target_entry_id:
            continue
        coordinator = getattr(entry, "runtime_data", None)
        if coordinator is None or not hasattr(coordinator, "_ledger"):
            continue
        await coordinator._ledger.async_reset()
        await coordinator.async_refresh()
        _LOGGER.info("Reset forecast verification ledger and calibration for %s", entry.title)


async def _async_export_ledger(hass: HomeAssistant, call: ServiceCall) -> ServiceResponse:
    """Handle the zambretti_sager.export_ledger service call."""
    target_entry_id: str | None = call.data.get("entry_id")
    export_format: str = call.data.get("format", "json")
    stations: list[dict] = []
    for entry in hass.config_entries.async_entries(DOMAIN):
        if target_entry_id and entry.entry_id != target_entry_id:
            continue
        coordinator = getattr(entry, "runtime_data", None)
        if coordinator is None or not hasattr(coordinator, "_ledger"):
            continue
        await coordinator._ledger.async_load()
        metadata = (
            coordinator.build_export_metadata()
            if hasattr(coordinator, "build_export_metadata")
            else {"entry_id": entry.entry_id, "title": entry.title}
        )
        stations.append(coordinator._ledger.export_data(export_format, metadata=metadata))

    if len(stations) == 1:
        return {**stations[0], "stations": stations}
    return {"format": export_format, "stations": stations}


async def _async_get_synoptic_summary(hass: HomeAssistant, call: ServiceCall) -> ServiceResponse:
    """Handle the zambretti_sager.get_synoptic_summary service call."""
    target_entry_id: str | None = call.data.get("entry_id")
    stations: list[dict] = []
    for entry in hass.config_entries.async_entries(DOMAIN):
        if target_entry_id and entry.entry_id != target_entry_id:
            continue
        coordinator = getattr(entry, "runtime_data", None)
        if coordinator is None or not hasattr(coordinator, "build_synoptic_summary"):
            continue
        stations.append(coordinator.build_synoptic_summary())

    if len(stations) == 1:
        return {**stations[0], "stations": stations}
    return {"stations": stations}


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    """Set up the Zambretti & Sager domain.

    Called once when Home Assistant loads the integration.
    Registers the WebSocket version command, services, and the Lovelace JavaScript card.
    """
    websocket_api.async_register_command(hass, _ws_get_version)
    if not hass.services.has_service(DOMAIN, SERVICE_RESET_CALIBRATION):

        async def _handle_reset(call: ServiceCall) -> None:
            await _async_reset_calibration(hass, call)

        hass.services.async_register(
            DOMAIN,
            SERVICE_RESET_CALIBRATION,
            _handle_reset,
            schema=SERVICE_RESET_SCHEMA,
        )
    if not hass.services.has_service(DOMAIN, SERVICE_EXPORT_LEDGER):

        async def _handle_export(call: ServiceCall) -> ServiceResponse:
            return await _async_export_ledger(hass, call)

        hass.services.async_register(
            DOMAIN,
            SERVICE_EXPORT_LEDGER,
            _handle_export,
            schema=SERVICE_EXPORT_LEDGER_SCHEMA,
            supports_response=SupportsResponse.ONLY,
        )
    if not hass.services.has_service(DOMAIN, SERVICE_GET_SYNOPTIC_SUMMARY):

        async def _handle_synoptic(call: ServiceCall) -> ServiceResponse:
            return await _async_get_synoptic_summary(hass, call)

        hass.services.async_register(
            DOMAIN,
            SERVICE_GET_SYNOPTIC_SUMMARY,
            _handle_synoptic,
            schema=SERVICE_SYNOPTIC_SCHEMA,
            supports_response=SupportsResponse.ONLY,
        )
    await _async_setup_frontend(hass)
    return True


# ── async_setup_entry ─────────────────────────────────────────────────────


async def async_setup_entry(hass: HomeAssistant, entry: ZambrettiConfigEntry) -> bool:
    """Set up Zambretti & Sager from a config entry (via UI)."""
    _LOGGER.info("Initializing Zambretti & Sager for: %s", entry.title)

    # Ensure frontend static path and resource are registered
    await _async_setup_frontend(hass)

    coordinator = await async_create_coordinator(hass, entry)
    entry.runtime_data = coordinator

    # Reload entry when options are updated
    entry.async_on_unload(entry.add_update_listener(_update_listener))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def _update_listener(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Reload the config entry when options change."""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ZambrettiConfigEntry) -> bool:
    """Unload a config entry (called when entry is removed)."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass: HomeAssistant, entry: ZambrettiConfigEntry) -> None:
    """Handle removal of a config entry and clean up Lovelace card resources if no entries remain."""
    current_entries = [
        e for e in hass.config_entries.async_entries(DOMAIN) if e.entry_id != entry.entry_id
    ]
    if not current_entries:
        _LOGGER.info("Last Zambretti & Sager entry removed — cleaning up Lovelace resources")
        hass_data = getattr(hass, "data", None)
        if isinstance(hass_data, dict) and DOMAIN in hass_data:
            hass_data[DOMAIN].pop("_frontend_registered", None)
        try:
            registrar = JSModuleRegistration(hass)
            await registrar.async_unregister()
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning("Failed to unregister Zambretti card resources: %s", err)
