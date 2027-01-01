"""Config flow for the Zambretti & Sager integration."""

from __future__ import annotations

from typing import Any

from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.helpers import selector
import voluptuous as vol

from .const import (
    CONF_CLOUD_SENSOR,
    CONF_ELEVATION,
    CONF_FALLING_RAPID_THRESHOLD,
    CONF_FOG_HUMIDITY_THRESHOLD,
    CONF_FROST_TEMP_THRESHOLD,
    CONF_HUMIDITY_SENSOR,
    CONF_LATITUDE,
    CONF_LONGITUDE,
    CONF_PRESSURE_SENSOR,
    CONF_RAIN_SENSOR,
    CONF_STORM_PRECIP_THRESHOLD,
    CONF_TEMPERATURE_SENSOR,
    CONF_USE_SEA_LEVEL,
    CONF_WIND_SENSOR,
    CONF_WIND_SPEED_SENSOR,
    DEFAULT_FALLING_RAPID_THRESHOLD,
    DEFAULT_FOG_HUMIDITY_THRESHOLD,
    DEFAULT_FROST_TEMP_THRESHOLD,
    DEFAULT_STORM_PRECIP_THRESHOLD,
    DOMAIN,
)

CONF_LOCATION = "location"
OPTIONAL_ENTITY_KEYS = (
    CONF_WIND_SENSOR,
    CONF_WIND_SPEED_SENSOR,
    CONF_TEMPERATURE_SENSOR,
    CONF_HUMIDITY_SENSOR,
    CONF_RAIN_SENSOR,
    CONF_CLOUD_SENSOR,
)

PRESSURE_SENSOR_SELECTOR = selector.EntitySelector(
    selector.EntitySelectorConfig(
        domain="sensor",
        device_class=["atmospheric_pressure", "pressure"],
    )
)

WIND_SENSOR_SELECTOR = selector.EntitySelector(
    selector.EntitySelectorConfig(
        domain="sensor",
    )
)

WIND_SPEED_SENSOR_SELECTOR = selector.EntitySelector(
    selector.EntitySelectorConfig(
        domain="sensor",
        device_class="wind_speed",
    )
)

RAIN_SENSOR_SELECTOR = selector.EntitySelector(
    selector.EntitySelectorConfig(
        domain=["sensor", "binary_sensor"],
    )
)

CLOUD_SENSOR_SELECTOR = selector.EntitySelector(
    selector.EntitySelectorConfig(
        domain="sensor",
    )
)

TEMPERATURE_SENSOR_SELECTOR = selector.EntitySelector(
    selector.EntitySelectorConfig(
        domain="sensor",
        device_class="temperature",
    )
)

HUMIDITY_SENSOR_SELECTOR = selector.EntitySelector(
    selector.EntitySelectorConfig(
        domain="sensor",
        device_class="humidity",
    )
)


def _threshold_selector(minimum: float, maximum: float, step: float, unit: str):
    """Return a boxed numeric selector for an alert threshold."""
    return selector.NumberSelector(
        selector.NumberSelectorConfig(
            min=minimum,
            max=maximum,
            step=step,
            mode=selector.NumberSelectorMode.BOX,
            unit_of_measurement=unit,
        )
    )


def _normalize_optional_entities(data: dict) -> dict:
    """Normalize empty optional sensor entries to None."""
    normalized = dict(data)
    for key in OPTIONAL_ENTITY_KEYS:
        val = normalized.get(key)
        if val is None or (isinstance(val, str) and not val.strip()):
            normalized[key] = None
    return normalized


def _get_entry_value(entry: config_entries.ConfigEntry, key: str, default: Any = None) -> Any:
    """Return option value if key is present in options, else fall back to data."""
    if key in entry.options:
        return entry.options[key]
    return entry.data.get(key, default)


def _apply_location(data: dict) -> dict:
    """Extract latitude/longitude from the location selector."""
    normalized = dict(data)
    if CONF_LOCATION in normalized:
        location = normalized.pop(CONF_LOCATION)
        normalized[CONF_LATITUDE] = location.get("latitude")
        normalized[CONF_LONGITUDE] = location.get("longitude")
    return normalized


def _build_options_schema(
    entry: config_entries.ConfigEntry,
    default_lat: float,
    default_lon: float,
) -> vol.Schema:
    """Build unified schema for reconfigure and options flow."""
    current_pressure = _get_entry_value(entry, CONF_PRESSURE_SENSOR)
    current_wind = _get_entry_value(entry, CONF_WIND_SENSOR)
    current_wind_speed = _get_entry_value(entry, CONF_WIND_SPEED_SENSOR)
    current_temp = _get_entry_value(entry, CONF_TEMPERATURE_SENSOR)
    current_humidity = _get_entry_value(entry, CONF_HUMIDITY_SENSOR)
    current_use_sea_level = _get_entry_value(entry, CONF_USE_SEA_LEVEL, False)
    current_lat = _get_entry_value(entry, CONF_LATITUDE)
    current_lon = _get_entry_value(entry, CONF_LONGITUDE)
    current_rain = _get_entry_value(entry, CONF_RAIN_SENSOR)
    current_cloud = _get_entry_value(entry, CONF_CLOUD_SENSOR)
    current_falling = _get_entry_value(
        entry, CONF_FALLING_RAPID_THRESHOLD, DEFAULT_FALLING_RAPID_THRESHOLD
    )
    current_storm = _get_entry_value(
        entry, CONF_STORM_PRECIP_THRESHOLD, DEFAULT_STORM_PRECIP_THRESHOLD
    )
    current_frost = _get_entry_value(entry, CONF_FROST_TEMP_THRESHOLD, DEFAULT_FROST_TEMP_THRESHOLD)
    current_fog = _get_entry_value(
        entry, CONF_FOG_HUMIDITY_THRESHOLD, DEFAULT_FOG_HUMIDITY_THRESHOLD
    )

    default_location = {
        "latitude": current_lat if current_lat is not None else default_lat,
        "longitude": current_lon if current_lon is not None else default_lon,
    }

    schema_dict = {
        vol.Required(CONF_PRESSURE_SENSOR, default=current_pressure): PRESSURE_SENSOR_SELECTOR,
    }
    if current_wind:
        schema_dict[vol.Optional(CONF_WIND_SENSOR, default=current_wind)] = WIND_SENSOR_SELECTOR
    else:
        schema_dict[vol.Optional(CONF_WIND_SENSOR)] = WIND_SENSOR_SELECTOR

    if current_wind_speed:
        schema_dict[vol.Optional(CONF_WIND_SPEED_SENSOR, default=current_wind_speed)] = (
            WIND_SPEED_SENSOR_SELECTOR
        )
    else:
        schema_dict[vol.Optional(CONF_WIND_SPEED_SENSOR)] = WIND_SPEED_SENSOR_SELECTOR

    if current_temp:
        schema_dict[vol.Optional(CONF_TEMPERATURE_SENSOR, default=current_temp)] = (
            TEMPERATURE_SENSOR_SELECTOR
        )
    else:
        schema_dict[vol.Optional(CONF_TEMPERATURE_SENSOR)] = TEMPERATURE_SENSOR_SELECTOR

    if current_humidity:
        schema_dict[vol.Optional(CONF_HUMIDITY_SENSOR, default=current_humidity)] = (
            HUMIDITY_SENSOR_SELECTOR
        )
    else:
        schema_dict[vol.Optional(CONF_HUMIDITY_SENSOR)] = HUMIDITY_SENSOR_SELECTOR

    if current_rain:
        schema_dict[vol.Optional(CONF_RAIN_SENSOR, default=current_rain)] = RAIN_SENSOR_SELECTOR
    else:
        schema_dict[vol.Optional(CONF_RAIN_SENSOR)] = RAIN_SENSOR_SELECTOR

    if current_cloud:
        schema_dict[vol.Optional(CONF_CLOUD_SENSOR, default=current_cloud)] = CLOUD_SENSOR_SELECTOR
    else:
        schema_dict[vol.Optional(CONF_CLOUD_SENSOR)] = CLOUD_SENSOR_SELECTOR

    schema_dict[vol.Optional(CONF_FALLING_RAPID_THRESHOLD, default=current_falling)] = (
        _threshold_selector(0.3, 10.0, 0.1, "hPa/3h")
    )
    schema_dict[vol.Optional(CONF_STORM_PRECIP_THRESHOLD, default=current_storm)] = (
        _threshold_selector(30, 100, 1, "%")
    )
    schema_dict[vol.Optional(CONF_FROST_TEMP_THRESHOLD, default=current_frost)] = (
        _threshold_selector(-20.0, 10.0, 0.1, "°C")
    )
    schema_dict[vol.Optional(CONF_FOG_HUMIDITY_THRESHOLD, default=current_fog)] = (
        _threshold_selector(70.0, 100.0, 1.0, "%")
    )

    schema_dict[vol.Optional(CONF_USE_SEA_LEVEL, default=current_use_sea_level)] = (
        selector.BooleanSelector()
    )
    schema_dict[vol.Optional(CONF_LOCATION, default=default_location)] = selector.LocationSelector(
        selector.LocationSelectorConfig(radius=False, icon="mdi:map-marker")
    )
    return vol.Schema(schema_dict)


class ZambrettiSagerConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Config flow for setting up a new Zambretti & Sager entry."""

    VERSION = 1

    async def async_step_user(self, user_input=None):
        """Handle the initial step shown to the user."""
        if user_input is not None:
            user_input = _normalize_optional_entities(_apply_location(user_input))

            # Use the pressure sensor entity_id as unique_id to prevent
            # duplicate entries for the same sensor
            await self.async_set_unique_id(f"{DOMAIN}_{user_input[CONF_PRESSURE_SENSOR]}")
            self._abort_if_unique_id_configured()

            title = "Weather Forecaster"
            if getattr(self, "hass", None) is not None:
                state = self.hass.states.get(user_input[CONF_PRESSURE_SENSOR])
                friendly_name = (
                    state.attributes.get("friendly_name")
                    if state is not None and getattr(state, "attributes", None)
                    else None
                )
                if isinstance(friendly_name, str) and friendly_name.strip():
                    title = friendly_name.strip()

            return self.async_create_entry(title=title, data=user_input)

        default_location = {
            "latitude": self.hass.config.latitude,
            "longitude": self.hass.config.longitude,
        }

        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_PRESSURE_SENSOR): PRESSURE_SENSOR_SELECTOR,
                    vol.Optional(CONF_WIND_SENSOR): WIND_SENSOR_SELECTOR,
                    vol.Optional(CONF_WIND_SPEED_SENSOR): WIND_SPEED_SENSOR_SELECTOR,
                    vol.Optional(CONF_TEMPERATURE_SENSOR): TEMPERATURE_SENSOR_SELECTOR,
                    vol.Optional(CONF_HUMIDITY_SENSOR): HUMIDITY_SENSOR_SELECTOR,
                    vol.Optional(CONF_RAIN_SENSOR): RAIN_SENSOR_SELECTOR,
                    vol.Optional(CONF_CLOUD_SENSOR): CLOUD_SENSOR_SELECTOR,
                    vol.Optional(
                        CONF_FALLING_RAPID_THRESHOLD,
                        default=DEFAULT_FALLING_RAPID_THRESHOLD,
                    ): _threshold_selector(0.3, 10.0, 0.1, "hPa/3h"),
                    vol.Optional(
                        CONF_STORM_PRECIP_THRESHOLD,
                        default=DEFAULT_STORM_PRECIP_THRESHOLD,
                    ): _threshold_selector(30, 100, 1, "%"),
                    vol.Optional(
                        CONF_FROST_TEMP_THRESHOLD,
                        default=DEFAULT_FROST_TEMP_THRESHOLD,
                    ): _threshold_selector(-20.0, 10.0, 0.1, "°C"),
                    vol.Optional(
                        CONF_FOG_HUMIDITY_THRESHOLD,
                        default=DEFAULT_FOG_HUMIDITY_THRESHOLD,
                    ): _threshold_selector(70.0, 100.0, 1.0, "%"),
                    vol.Optional(CONF_USE_SEA_LEVEL, default=False): selector.BooleanSelector(),
                    vol.Optional(
                        CONF_LOCATION, default=default_location
                    ): selector.LocationSelector(
                        selector.LocationSelectorConfig(radius=False, icon="mdi:map-marker")
                    ),
                }
            ),
        )

    async def async_step_reconfigure(self, user_input=None):
        """Handle reconfiguring an existing Zambretti & Sager entry."""
        entry = self._get_reconfigure_entry()

        if user_input is not None:
            user_input = _normalize_optional_entities(_apply_location(user_input))
            new_unique_id = f"{DOMAIN}_{user_input[CONF_PRESSURE_SENSOR]}"
            if new_unique_id != entry.unique_id:
                await self.async_set_unique_id(new_unique_id)
                self._abort_if_unique_id_configured()
                self.hass.config_entries.async_update_entry(entry, unique_id=new_unique_id)

            new_data = {**entry.data, **user_input}
            if user_input.get(CONF_LATITUDE) != entry.data.get(CONF_LATITUDE) or user_input.get(
                CONF_LONGITUDE
            ) != entry.data.get(CONF_LONGITUDE):
                new_data.pop(CONF_ELEVATION, None)

            return self.async_update_reload_and_abort(
                entry,
                data=new_data,
                reason="reconfigure_successful",
            )

        schema = _build_options_schema(entry, self.hass.config.latitude, self.hass.config.longitude)
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=schema,
        )

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: config_entries.ConfigEntry,
    ) -> ZambrettiSagerOptionsFlowHandler:
        """Return the options flow handler for this entry."""
        return ZambrettiSagerOptionsFlowHandler()


class ZambrettiSagerOptionsFlowHandler(config_entries.OptionsFlow):
    """Options flow for updating an existing Zambretti & Sager entry."""

    async def async_step_init(self, user_input=None):
        """Handle the options form, pre-populated with current settings."""
        if user_input is not None:
            user_input = _normalize_optional_entities(_apply_location(user_input))
            new_options = dict(user_input)
            if user_input.get(CONF_LATITUDE) != _get_entry_value(
                self.config_entry, CONF_LATITUDE
            ) or user_input.get(CONF_LONGITUDE) != _get_entry_value(
                self.config_entry, CONF_LONGITUDE
            ):
                # Store None in options so async_create_coordinator re-resolves
                # elevation for the new coordinates in a single reload.
                new_options[CONF_ELEVATION] = None
            return self.async_create_entry(title="", data=new_options)

        entry = self.config_entry
        schema = _build_options_schema(entry, self.hass.config.latitude, self.hass.config.longitude)
        return self.async_show_form(
            step_id="init",
            data_schema=schema,
        )
