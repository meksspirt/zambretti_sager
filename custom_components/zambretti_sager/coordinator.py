"""Data coordinator for the Zambretti & Sager integration."""

from __future__ import annotations

from collections.abc import Callable
import contextlib
import datetime
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import UnitOfSpeed, UnitOfTemperature
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util
from homeassistant.util.unit_conversion import SpeedConverter, TemperatureConverter

from .algorithms import (
    WMO_TENDENCY_DESCRIPTIONS,
    classify_zambretti_trend,
    get_season_sign,
    get_wind_adjustment_sign,
    linear_pressure_trend,
)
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
    EVENT_FORECAST_CHANGED,
    EVENT_HORIZON_CHANGED,
    EVENT_PRESSURE_DROP,
    SEA_LEVEL_SENSOR_HINTS,
    VERSION,
)
from .elevation import async_resolve_elevation
from .forecast_engine import ForecastData, ForecastEngine, WeatherObservations
from .history import (
    PressureHistoryBuffer,
    TemperatureHistoryBuffer,
    WindHistoryBuffer,
    async_get_history_pressures_batch_from_recorder,
    async_warm_history_buffer,
    async_warm_temperature_buffer,
    async_warm_wind_buffer,
)
from .ledger import ForecastLedger
from .pressure_util import (
    calculate_sea_level_pressure,
    parse_pressure_hpa,
)

_LOGGER = logging.getLogger(__name__)

UPDATE_INTERVAL = datetime.timedelta(minutes=5)
HISTORY_HOURS = (3, 6, 12, 24)
BUFFER_WARM_HOURS = 25
HISTORY_FALLBACK_INTERVAL = datetime.timedelta(minutes=15)
PRESSURE_WATCHER_MIN_INTERVAL = datetime.timedelta(seconds=60)
PRESSURE_UNAVAILABLE_GRACE = datetime.timedelta(minutes=15)
MIN_PRECIP_RATE_MMH = 0.2
MIN_PRECIP_RATE_INH = 0.008

_INVALID_STATES = frozenset({"unknown", "unavailable", "none", ""})

type ZambrettiConfigEntry = ConfigEntry["ZambrettiSagerCoordinator"]

# Re-export for backward compatibility
__all__ = [
    "ForecastData",
    "ZambrettiConfigEntry",
    "ZambrettiSagerCoordinator",
    "async_create_coordinator",
]


class ZambrettiSagerCoordinator(DataUpdateCoordinator[ForecastData]):
    """Collects weather observations and coordinates forecast updates."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, altitude: float | None) -> None:
        try:
            super().__init__(
                hass,
                _LOGGER,
                config_entry=entry,
                name=DOMAIN,
                update_interval=UPDATE_INTERVAL,
            )
        except TypeError:
            super().__init__(
                hass,
                _LOGGER,
                name=DOMAIN,
                update_interval=UPDATE_INTERVAL,
            )
        self.entry = entry
        self.altitude = altitude
        self._sea_level_warning_logged = False
        self._unsub_state_listener = None
        self._last_pressure_id: str | None = None
        self._last_watcher_refresh: datetime.datetime | None = None

        # In-memory rolling history buffers (raw hPa, MSLP hPa, wind direction, 12h temperature)
        self._history_buffer = PressureHistoryBuffer()
        self._raw_history_buffer = PressureHistoryBuffer()
        self._wind_history_buffer = WindHistoryBuffer()
        self._temp_history_buffer = TemperatureHistoryBuffer()
        self._history_warmed = False
        self._wind_history_warmed = False
        self._temp_history_warmed = False
        self._last_history_fallback: datetime.datetime | None = None
        self._last_rain_total: float | None = None
        self._last_mslp_temp: float | None = None
        self._last_mslp_applied: bool = False
        self._pressure_unavailable_since: datetime.datetime | None = None
        self._last_zambretti_trend: str | None = None

        # State tracking for clean, low-frequency logging
        self._last_logged_zambretti: str | None = None
        self._last_logged_trend: str | None = None
        self._first_forecast_logged = False

        # Forecast verification ledger (persistent, self-calibrating)
        self._ledger = ForecastLedger(hass, entry.entry_id)

        # Load sensor entity IDs and thresholds from config entry
        self._update_sensor_ids()

        # Register cleanup on unload
        entry.async_on_unload(self._stop_pressure_watcher)

    def _update_sensor_ids(self) -> None:
        """Update sensor entity IDs from config entry on reload."""
        entry = self.entry
        new_pressure_id = (
            entry.options.get(CONF_PRESSURE_SENSOR)
            if CONF_PRESSURE_SENSOR in entry.options
            else entry.data[CONF_PRESSURE_SENSOR]
        )
        if new_pressure_id != self._last_pressure_id:
            self._sea_level_warning_logged = False
            self._last_pressure_id = new_pressure_id
            self._history_buffer.clear()
            self._raw_history_buffer.clear()
            self._history_warmed = False
            self._last_history_fallback = None
            self._first_forecast_logged = False
            self._last_logged_zambretti = None
            self._last_logged_trend = None
            self._last_mslp_temp = None
            self._last_mslp_applied = False
            self._pressure_unavailable_since = None

        self.pressure_id = new_pressure_id
        new_wind_id = (
            entry.options.get(CONF_WIND_SENSOR)
            if CONF_WIND_SENSOR in entry.options
            else entry.data.get(CONF_WIND_SENSOR)
        )
        if new_wind_id != getattr(self, "wind_id", None):
            self._wind_history_buffer.clear()
            self._wind_history_warmed = False
        self.wind_id = new_wind_id
        self.wind_speed_id = (
            entry.options.get(CONF_WIND_SPEED_SENSOR)
            if CONF_WIND_SPEED_SENSOR in entry.options
            else entry.data.get(CONF_WIND_SPEED_SENSOR)
        )
        new_temp_id = (
            entry.options.get(CONF_TEMPERATURE_SENSOR)
            if CONF_TEMPERATURE_SENSOR in entry.options
            else entry.data.get(CONF_TEMPERATURE_SENSOR)
        )
        if new_temp_id != getattr(self, "temp_id", None):
            self._temp_history_buffer.clear()
            self._temp_history_warmed = False
        self.temp_id = new_temp_id
        self.humidity_id = (
            entry.options.get(CONF_HUMIDITY_SENSOR)
            if CONF_HUMIDITY_SENSOR in entry.options
            else entry.data.get(CONF_HUMIDITY_SENSOR)
        )
        self.cloud_id = (
            entry.options.get(CONF_CLOUD_SENSOR)
            if CONF_CLOUD_SENSOR in entry.options
            else entry.data.get(CONF_CLOUD_SENSOR)
        )
        self.use_sea_level = (
            entry.options.get(CONF_USE_SEA_LEVEL)
            if CONF_USE_SEA_LEVEL in entry.options
            else entry.data.get(CONF_USE_SEA_LEVEL, False)
        )
        self.latitude = (
            entry.options.get(CONF_LATITUDE)
            if CONF_LATITUDE in entry.options
            else entry.data.get(CONF_LATITUDE)
        )
        self.longitude = (
            entry.options.get(CONF_LONGITUDE)
            if CONF_LONGITUDE in entry.options
            else entry.data.get(CONF_LONGITUDE)
        )
        new_rain_id = (
            entry.options.get(CONF_RAIN_SENSOR)
            if CONF_RAIN_SENSOR in entry.options
            else entry.data.get(CONF_RAIN_SENSOR)
        )
        if new_rain_id != getattr(self, "rain_id", None):
            self._last_rain_total = None
        self.rain_id = new_rain_id

        # Alert thresholds (options flow overrides the integration defaults)
        self.falling_rapid_threshold = float(
            entry.options.get(
                CONF_FALLING_RAPID_THRESHOLD,
                entry.data.get(CONF_FALLING_RAPID_THRESHOLD, DEFAULT_FALLING_RAPID_THRESHOLD),
            )
        )
        self.storm_precip_threshold = int(
            entry.options.get(
                CONF_STORM_PRECIP_THRESHOLD,
                entry.data.get(CONF_STORM_PRECIP_THRESHOLD, DEFAULT_STORM_PRECIP_THRESHOLD),
            )
        )
        self.frost_temp_threshold = float(
            entry.options.get(
                CONF_FROST_TEMP_THRESHOLD,
                entry.data.get(CONF_FROST_TEMP_THRESHOLD, DEFAULT_FROST_TEMP_THRESHOLD),
            )
        )
        self.fog_humidity_threshold = float(
            entry.options.get(
                CONF_FOG_HUMIDITY_THRESHOLD,
                entry.data.get(CONF_FOG_HUMIDITY_THRESHOLD, DEFAULT_FOG_HUMIDITY_THRESHOLD),
            )
        )

    def _start_pressure_watcher(self) -> None:
        """Subscribe to pressure sensor state changes for immediate updates."""
        if self._unsub_state_listener:
            return

        @callback
        def _on_pressure_state_change(event) -> None:
            new_state = event.data.get("new_state")
            if not new_state or new_state.state in _INVALID_STATES:
                return

            # Throttle pressure-triggered refreshes so a chatty sensor cannot
            # cause an update storm. The regular polling interval still runs.
            now = dt_util.utcnow()
            if (
                self._last_watcher_refresh is not None
                and now - self._last_watcher_refresh < PRESSURE_WATCHER_MIN_INTERVAL
            ):
                _LOGGER.debug(
                    "Skipping pressure-triggered refresh for %s (throttled)",
                    self.pressure_id,
                )
                return

            self._last_watcher_refresh = now
            _LOGGER.debug(
                "Pressure sensor %s became available (%s), triggering update",
                self.pressure_id,
                new_state.state,
            )
            self.hass.async_create_task(self.async_request_refresh())

        self._unsub_state_listener = async_track_state_change_event(
            self.hass, [self.pressure_id], _on_pressure_state_change
        )

    def _stop_pressure_watcher(self) -> None:
        """Unsubscribe from pressure sensor state change events."""
        if self._unsub_state_listener:
            self._unsub_state_listener()
            self._unsub_state_listener = None

    def _is_nighttime(self) -> bool:
        """Determine if it's currently night (using sun.sun elevation)."""
        sun_state = self.hass.states.get("sun.sun")
        return bool(sun_state and sun_state.attributes.get("elevation", 90) < 0)

    async def _async_update_data(self) -> ForecastData:
        """Fetch current pressure, history, and wind data, then compute forecast."""
        pressure_state = self.hass.states.get(self.pressure_id)
        if not pressure_state or pressure_state.state in _INVALID_STATES:
            _LOGGER.debug(
                "Pressure sensor %s not ready yet (state: %s), waiting for state change",
                self.pressure_id,
                pressure_state.state if pressure_state else "not found",
            )
            self._start_pressure_watcher()
            now_dt = dt_util.utcnow()
            if self._pressure_unavailable_since is None:
                self._pressure_unavailable_since = now_dt
            prev = getattr(self, "data", None)
            if (
                prev is not None
                and getattr(prev, "available", False)
                and (now_dt - self._pressure_unavailable_since) < PRESSURE_UNAVAILABLE_GRACE
            ):
                _LOGGER.debug(
                    "Holding previous forecast for %s during brief sensor outage",
                    self.pressure_id,
                )
                return prev
            return ForecastData(available=False)

        self._pressure_unavailable_since = None
        self._stop_pressure_watcher()

        try:
            p_now_raw = parse_pressure_hpa(pressure_state)
        except (TypeError, ValueError) as err:
            _LOGGER.error("Invalid pressure value for %s: %s", self.pressure_id, err)
            try:
                raise UpdateFailed(
                    f"Invalid pressure state for {self.pressure_id}",
                    translation_domain=DOMAIN,
                    translation_key="invalid_pressure",
                    translation_placeholders={"entity_id": self.pressure_id},
                ) from err
            except TypeError:
                raise UpdateFailed(f"Invalid pressure state for {self.pressure_id}") from err

        # Precompute temperature, 12h rolling mean temperature, and sea level classification
        temperature = self._get_temperature()
        temperature_available = self._is_temperature_available()
        is_sea_level = self._is_likely_sea_level_sensor()
        needs_mslp = bool(self.use_sea_level and self.altitude is not None and not is_sea_level)
        now_dt = dt_util.utcnow()

        if self.temp_id and not self._temp_history_warmed:
            await async_warm_temperature_buffer(
                self.hass,
                self.temp_id,
                self._temp_history_buffer,
            )
            self._temp_history_warmed = True
        if temperature_available:
            self._temp_history_buffer.append(now_dt, temperature)
        mean_temp = self._temp_history_buffer.mean_temperature(now_dt)
        mslp_temp = mean_temp if mean_temp is not None else temperature

        # Apply sea-level correction if enabled (using 12h mean temperature for WMO/PDAS stability)
        p_now = self._correct_pressure(p_now_raw, temperature=mslp_temp, is_sea_level=is_sea_level)

        corrector = self._create_pressure_corrector(
            temperature=mslp_temp, is_sea_level=is_sea_level
        )

        # Warm history buffer on first run with a single recorder query (raw hPa)
        if not self._history_warmed:
            await async_warm_history_buffer(
                self.hass,
                self.pressure_id,
                self._raw_history_buffer,
                hours=BUFFER_WARM_HOURS,
                pressure_corrector=None,
            )
            self._history_warmed = True
            _LOGGER.info(
                "History buffer initialized with %d points from recorder for %s",
                len(self._raw_history_buffer),
                self.pressure_id,
            )

        # Append current raw reading and rebuild MSLP history only when required
        # (initial fill, MSLP mode change, or 12h mean temperature shift >= 0.5 °C).
        self._raw_history_buffer.append(now_dt, p_now_raw)
        should_rebuild = (
            (len(self._history_buffer) == 0 and len(self._raw_history_buffer) > 0)
            or (
                len(self._raw_history_buffer) > 1
                and needs_mslp
                and (
                    not self._last_mslp_applied
                    or self._last_mslp_temp is None
                    or abs(mslp_temp - self._last_mslp_temp) >= 0.5
                )
            )
            or (len(self._raw_history_buffer) > 1 and not needs_mslp and self._last_mslp_applied)
        )
        if should_rebuild:
            self._history_buffer.clear()
            for ts, raw_p in self._raw_history_buffer.entries:
                self._history_buffer.append(ts, corrector(raw_p))
            self._last_mslp_temp = mslp_temp
            self._last_mslp_applied = needs_mslp
        else:
            self._history_buffer.append(now_dt, p_now)

        history_pressures = await self._fetch_history_pressures(
            now_dt, pressure_corrector=corrector
        )
        wind = self._get_wind_direction()
        wind_speed = self._get_wind_speed()
        if self.wind_id and not self._wind_history_warmed:
            await async_warm_wind_buffer(
                self.hass,
                self.wind_id,
                self._wind_history_buffer,
            )
            self._wind_history_warmed = True
        if wind is not None:
            self._wind_history_buffer.append(now_dt, wind)
        wind_evolution = self._wind_history_buffer.classify_evolution(now_dt, wind_speed=wind_speed)
        humidity = self._get_humidity()
        is_night = self._is_nighttime()
        cloud_coverage = self._get_cloud_coverage(is_night=is_night)
        rain = self._get_rain()
        pressure_age_seconds = self._pressure_age_seconds(pressure_state, now_dt)

        # Historical pressures (already sea-level corrected via buffer or batch query).
        # Only the 3h point is allowed to fall back to the current reading: using it
        # for 6/12/24h would fabricate a flat trend that never existed.
        p_3h = history_pressures.get(3)
        if p_3h is None:
            p_3h = p_now
        p_6h = history_pressures.get(6)
        p_12h = history_pressures.get(12)
        p_24h = history_pressures.get(24)
        p_1_5h = self._history_buffer.get_pressure_at(now_dt - datetime.timedelta(minutes=90))

        # Least-squares regression over the recent buffer, used as a third model
        # and to smooth the extrapolation rate.
        trend_rate_3h, trend_r2 = linear_pressure_trend(
            self._history_buffer.entries, now_dt, hours=6
        )

        await self._ledger.async_load()

        station_baseline = self._ledger.station_baseline
        if station_baseline is None:
            baseline_points = [p for p in (p_now, p_6h, p_12h, p_24h) if p is not None]
            if len(baseline_points) >= 2:
                station_baseline = round(sum(baseline_points) / len(baseline_points), 1)

        prev_data = getattr(self, "data", None)
        previous_confidence = (
            prev_data.confidence
            if prev_data is not None and getattr(prev_data, "available", False)
            else None
        )

        observations = WeatherObservations(
            p_now=p_now,
            p_3h=p_3h,
            p_6h=p_6h,
            p_12h=p_12h,
            p_24h=p_24h,
            p_1_5h=p_1_5h,
            raw_pressure=p_now_raw,
            wind_degrees=wind,
            wind_speed=wind_speed,
            wind_evolution=wind_evolution,
            humidity=humidity,
            cloud_coverage=cloud_coverage,
            temperature=temperature,
            temperature_available=temperature_available,
            altitude=self.altitude,
            latitude=self.latitude,
            longitude=self.longitude,
            is_night=is_night,
            rain=rain,
            pressure_age_seconds=pressure_age_seconds,
            trend_rate_3h=trend_rate_3h,
            trend_r2=trend_r2,
            station_baseline=station_baseline,
            previous_confidence=previous_confidence,
            previous_zambretti_trend=self._last_zambretti_trend,
            calibration_damping=self._ledger.damping,
            calibration_wind_factor=self._ledger.wind_factor,
            calibration_seasonal_factor=self._ledger.seasonal_factor,
            calibration_precip_bias=self._ledger.precip_bias,
            calibration_precip_scale=self._ledger.precip_scale,
            calibration_pressure_bias=self._ledger.pressure_bias,
            timestamp=now_dt,
        )

        forecast_data = ForecastEngine.compute(observations)
        delta_6h = round(p_now - p_6h, 2) if p_6h is not None else None
        self._last_zambretti_trend = classify_zambretti_trend(
            forecast_data.tide_adjusted_delta_3h
            if forecast_data.tide_adjusted_delta_3h is not None
            else (forecast_data.delta_3h or 0.0),
            delta_6h=delta_6h,
            trend_r2=trend_r2,
            previous_trend=self._last_zambretti_trend,
        )

        # Track rain and intermediate pressures across active forecast windows,
        # verify matured forecasts, then record this snapshot. Do not pass a
        # future forecast state as actual_state; verification checks observed
        # pressure and rain.
        await self._ledger.async_observe_rain(rain, now_dt)
        await self._ledger.async_observe_pressure(forecast_data.p_now, now_dt)
        await self._ledger.async_verify(
            forecast_data.p_now,
            None,
            now_dt,
            rain=rain,
        )
        await self._ledger.async_record(
            forecast_data,
            now_dt,
            rain=rain,
            wind_adjustment_sign=get_wind_adjustment_sign(wind, self.latitude),
            season_sign=get_season_sign(now_dt.month, self.latitude),
            is_morning_solar=forecast_data.is_morning_solar,
        )
        forecast_data.forecast_accuracy = self._ledger.accuracy
        forecast_data.last_forecast_hit = self._ledger.last_hit
        forecast_data.calibration_samples = self._ledger.calibration_samples
        forecast_data.adaptive_damping = self._ledger.damping
        forecast_data.wind_factor = self._ledger.wind_factor
        forecast_data.seasonal_factor = self._ledger.seasonal_factor
        forecast_data.precip_bias = self._ledger.precip_bias
        forecast_data.precip_scale = self._ledger.precip_scale
        forecast_data.pressure_bias = self._ledger.pressure_bias
        forecast_data.mae_6h = self._ledger.mae_6h
        forecast_data.mae_12h = self._ledger.mae_12h
        forecast_data.mae_24h = self._ledger.mae_24h
        forecast_data.skill_score_24h = self._ledger.skill_score_24h
        forecast_data.rain_accuracy = self._ledger.rain_accuracy
        forecast_data.rain_brier_score = self._ledger.rain_brier_score
        forecast_data.rain_climatology_rate = self._ledger.rain_climatology_rate
        forecast_data.rain_brier_skill_score = self._ledger.rain_brier_skill_score
        forecast_data.rain_roc_auc = self._ledger.rain_roc_auc
        forecast_data.storm_csi = self._ledger.storm_csi
        forecast_data.storm_f1 = self._ledger.storm_f1
        forecast_data.morning_accuracy = self._ledger.morning_accuracy
        forecast_data.non_morning_accuracy = self._ledger.non_morning_accuracy

        self._fire_events(forecast_data)

        # Log on first startup, or only when forecast state or trend direction changes
        if not self._first_forecast_logged:
            _LOGGER.info(
                "Initial forecast established for %s: %s | Trend: %s (ΔP: %+.1f hPa/3h) | P: %.1f hPa | Rain: %d%%",
                self.entry.title,
                forecast_data.zambretti_state,
                forecast_data.trend_label,
                forecast_data.delta_3h or 0.0,
                forecast_data.p_now or 0.0,
                forecast_data.precip_probability or 0,
            )
            self._first_forecast_logged = True
            self._last_logged_zambretti = forecast_data.zambretti_state
            self._last_logged_trend = forecast_data.trend_label
        elif (
            forecast_data.zambretti_state != self._last_logged_zambretti
            or forecast_data.trend_label != self._last_logged_trend
        ):
            _LOGGER.info(
                "Forecast changed for %s: %s (was: %s) | Trend: %s (ΔP: %+.1f hPa/3h) | P: %.1f hPa | Rain: %d%%",
                self.entry.title,
                forecast_data.zambretti_state,
                self._last_logged_zambretti or "none",
                forecast_data.trend_label,
                forecast_data.delta_3h or 0.0,
                forecast_data.p_now or 0.0,
                forecast_data.precip_probability or 0,
            )
            self._last_logged_zambretti = forecast_data.zambretti_state
            self._last_logged_trend = forecast_data.trend_label

        _LOGGER.debug(
            "Coordinator update: p_now=%.1f delta_3h=%.2f zambretti=%s sager=%s consensus=%s confidence=%s night=%s (buffer: %d pts)",
            forecast_data.p_now or 0.0,
            forecast_data.delta_3h or 0.0,
            forecast_data.zambretti_state,
            forecast_data.sager_state,
            forecast_data.consensus_state,
            forecast_data.confidence,
            forecast_data.is_night,
            len(self._history_buffer),
        )

        return forecast_data

    def _fire_events(self, forecast: ForecastData) -> None:
        """Fire bus events when the forecast, horizons, or pressure alert change."""
        previous = getattr(self, "data", None)
        if previous is None or not getattr(previous, "available", False):
            return

        entry_id = getattr(self.entry, "entry_id", None)

        if forecast.zambretti_state != previous.zambretti_state:
            self.hass.bus.async_fire(
                EVENT_FORECAST_CHANGED,
                {
                    "entry_id": entry_id,
                    "old_state": previous.zambretti_state,
                    "new_state": forecast.zambretti_state,
                    "trend_label": forecast.trend_label,
                    "confidence": forecast.confidence,
                },
            )

        horizon_changes = {
            horizon: {"old": getattr(previous, key), "new": getattr(forecast, key)}
            for horizon, key in (
                ("6h", "zambretti_6h"),
                ("12h", "zambretti_12h"),
                ("24h", "zambretti_24h"),
            )
            if getattr(previous, key) != getattr(forecast, key)
        }
        if horizon_changes:
            self.hass.bus.async_fire(
                EVENT_HORIZON_CHANGED,
                {"entry_id": entry_id, "changes": horizon_changes},
            )

        if (
            forecast.delta_3h is not None
            and forecast.delta_3h <= -self.falling_rapid_threshold
            and (previous.delta_3h is None or previous.delta_3h > -self.falling_rapid_threshold)
        ):
            self.hass.bus.async_fire(
                EVENT_PRESSURE_DROP,
                {
                    "entry_id": entry_id,
                    "pressure": forecast.p_now,
                    "delta_3h": forecast.delta_3h,
                    "threshold": self.falling_rapid_threshold,
                },
            )

    def _get_temperature(self) -> float:
        """Return current temperature in °C using TemperatureConverter or fallback."""
        if not self.temp_id:
            return 15.0
        state = self.hass.states.get(self.temp_id)
        if not state or state.state in ("unknown", "unavailable"):
            return 15.0
        try:
            raw_val = float(state.state)
        except (ValueError, TypeError):
            return 15.0

        unit = state.attributes.get("unit_of_measurement")
        if unit and isinstance(unit, str):
            try:
                return float(TemperatureConverter.convert(raw_val, unit, UnitOfTemperature.CELSIUS))
            except Exception:
                unit_clean = unit.upper().replace("°", "").strip()
                if unit_clean == "F":
                    return (raw_val - 32.0) * 5.0 / 9.0
                if unit_clean == "K":
                    return raw_val - 273.15

        return raw_val

    def _is_temperature_available(self) -> bool:
        """Return True when a configured temperature sensor reports a numeric value."""
        if not self.temp_id:
            return False
        state = self.hass.states.get(self.temp_id)
        if not state or state.state in _INVALID_STATES:
            return False
        try:
            float(state.state)
        except (TypeError, ValueError):
            return False
        return True

    def _get_rain(self) -> bool | None:
        """Return True when the optional rain sensor reports precipitation."""
        if not self.rain_id:
            return None
        state = self.hass.states.get(self.rain_id)
        if not state or state.state is None:
            return None

        raw = str(state.state).strip().lower()
        if raw in ("unknown", "unavailable", ""):
            return None
        if raw in ("off", "false", "dry", "none", "no", "clear", "no_rain"):
            return False
        if raw in (
            "on",
            "true",
            "wet",
            "rain",
            "raining",
            "snow",
            "snowing",
            "drizzle",
            "sleet",
            "hail",
            "rain and snow",
            "mixed",
        ) or any(
            kw in raw for kw in ("rain", "snow", "drizzle", "sleet", "hail", "shower", "precip")
        ):
            return True

        try:
            val = float(raw)
        except (TypeError, ValueError):
            return None

        attrs = getattr(state, "attributes", None) or {}
        state_class = str(attrs.get("state_class", "")).lower()
        unit = str(attrs.get("unit_of_measurement", "")).lower().strip()
        device_class = str(attrs.get("device_class", "")).lower()
        is_cumulative = state_class in ("total", "total_increasing") or (
            device_class == "precipitation" and unit in ("mm", "cm", "in")
        )
        if is_cumulative:
            prev = self._last_rain_total
            self._last_rain_total = val
            if prev is None:
                return False
            if val < prev:
                # Counter reset (e.g. midnight daily reset)
                return val > 0
            return val > prev

        is_rate = device_class == "precipitation_intensity" or unit in ("mm/h", "in/h")
        if is_rate:
            threshold = MIN_PRECIP_RATE_INH if unit == "in/h" else MIN_PRECIP_RATE_MMH
            return val >= threshold

        return val > 0

    @staticmethod
    def _pressure_age_seconds(pressure_state, now: datetime.datetime) -> float | None:
        """Return the age of the current pressure reading in seconds."""
        last_ts = getattr(pressure_state, "last_reported", None)
        if not isinstance(last_ts, datetime.datetime):
            last_ts = getattr(pressure_state, "last_updated", None)
        if not isinstance(last_ts, datetime.datetime):
            return None
        if last_ts.tzinfo is None:
            last_ts = last_ts.replace(tzinfo=datetime.UTC)
        try:
            return max(0.0, (now - last_ts).total_seconds())
        except TypeError:
            return None

    def _is_likely_sea_level_sensor(self) -> bool:
        """Check if the pressure sensor already reports sea-level pressure (MSLP/QNH)."""
        state = self.hass.states.get(self.pressure_id)
        if not state:
            return False
        entity_id = self.pressure_id.lower()
        if any(hint in entity_id for hint in SEA_LEVEL_SENSOR_HINTS):
            return True
        for key in ("pressure_type", "sensor_type", "type"):
            value = str(state.attributes.get(key, "")).lower()
            if any(word in value for word in ("sea", "relative", "mslp")):
                return True
        return False

    def _create_pressure_corrector(
        self,
        temperature: float | None = None,
        is_sea_level: bool | None = None,
    ) -> Callable[[float], float]:
        """Return a pressure corrector closure with precomputed temperature and sea-level detection."""
        if not self.use_sea_level or self.altitude is None:
            return lambda raw_p: raw_p

        is_sea = self._is_likely_sea_level_sensor() if is_sea_level is None else is_sea_level
        if is_sea:
            if not self._sea_level_warning_logged:
                _LOGGER.warning(
                    "Pressure sensor %s appears to report sea level pressure; "
                    "skipping altitude correction to avoid double conversion",
                    self.pressure_id,
                )
                self._sea_level_warning_logged = True
            return lambda raw_p: raw_p

        temp = self._get_temperature() if temperature is None else temperature
        alt = self.altitude
        return lambda raw_p: calculate_sea_level_pressure(raw_p, temp, alt)

    def _correct_pressure(
        self,
        raw_pressure: float,
        temperature: float | None = None,
        is_sea_level: bool | None = None,
    ) -> float:
        """Apply sea-level pressure correction if enabled and sensor is absolute."""
        if not self.use_sea_level or self.altitude is None:
            return raw_pressure
        is_sea = self._is_likely_sea_level_sensor() if is_sea_level is None else is_sea_level
        if is_sea:
            if not self._sea_level_warning_logged:
                _LOGGER.warning(
                    "Pressure sensor %s appears to report sea level pressure; "
                    "skipping altitude correction to avoid double conversion",
                    self.pressure_id,
                )
                self._sea_level_warning_logged = True
            return raw_pressure
        temp = self._get_temperature() if temperature is None else temperature
        return calculate_sea_level_pressure(raw_pressure, temp, self.altitude)

    def _get_wind_direction(self) -> float | None:
        """Return wind direction in degrees or None."""
        if not self.wind_id:
            return None
        state = self.hass.states.get(self.wind_id)
        if not state or state.state in ("unknown", "unavailable"):
            return None

        # Check numeric state first
        try:
            return float(state.state)
        except (ValueError, TypeError):
            pass

        # Try attributes for numeric bearing/direction
        for attr in ("wind_bearing", "wind_degrees", "bearing", "degrees"):
            val = state.attributes.get(attr)
            if val is not None:
                try:
                    return float(val)
                except (ValueError, TypeError):
                    pass

        # Try converting compass string state (e.g. "N", "NE", "SW", etc.)
        compass_map = {
            "N": 0.0,
            "NNE": 22.5,
            "NE": 45.0,
            "ENE": 67.5,
            "E": 90.0,
            "ESE": 112.5,
            "SE": 135.0,
            "SSE": 157.5,
            "S": 180.0,
            "SSW": 202.5,
            "SW": 225.0,
            "WSW": 247.5,
            "W": 270.0,
            "WNW": 292.5,
            "NW": 315.0,
            "NNW": 337.5,
        }
        state_str = str(state.state).upper().strip()
        return compass_map.get(state_str)

    def _get_wind_speed(self) -> float | None:
        """Return wind speed in m/s using SpeedConverter or fallback."""
        using_dedicated = bool(self.wind_speed_id)
        sensor_id = self.wind_speed_id or self.wind_id
        if not sensor_id:
            return None
        state = self.hass.states.get(sensor_id)
        if not state or state.state in ("unknown", "unavailable"):
            return None

        raw_val: float | None = None
        if using_dedicated:
            with contextlib.suppress(ValueError, TypeError):
                raw_val = float(state.state)

        if raw_val is None:
            for attr in ("wind_speed", "speed"):
                val = state.attributes.get(attr)
                if val is not None:
                    try:
                        raw_val = float(val)
                        break
                    except (ValueError, TypeError):
                        pass

        if raw_val is None:
            return None

        unit = (
            state.attributes.get("unit_of_measurement")
            if using_dedicated
            else (state.attributes.get("wind_speed_unit") or state.attributes.get("speed_unit"))
        )
        if unit and isinstance(unit, str):
            try:
                return float(SpeedConverter.convert(raw_val, unit, UnitOfSpeed.METERS_PER_SECOND))
            except Exception:
                unit_clean = unit.lower().strip()
                if unit_clean in ("km/h", "kmh"):
                    return raw_val / 3.6
                if unit_clean in ("mph", "mi/h"):
                    return raw_val * 0.44704
                if unit_clean in ("kn", "kts", "knot", "knots"):
                    return raw_val * 0.514444
                if unit_clean in ("ft/s", "fps"):
                    return raw_val * 0.3048

        return raw_val

    def _get_humidity(self) -> float | None:
        """Return relative humidity in percent or None."""
        if not self.humidity_id:
            return None
        state = self.hass.states.get(self.humidity_id)
        if not state or state.state in ("unknown", "unavailable"):
            return None
        try:
            return float(state.state)
        except (ValueError, TypeError):
            return None

    def _get_cloud_coverage(self, is_night: bool = False) -> float | None:
        """Return estimated cloud coverage (0-100%) from an optional cloud/illuminance sensor."""
        cloud_id = getattr(self, "cloud_id", None)
        if not cloud_id:
            return None
        state = self.hass.states.get(cloud_id)
        if not state or state.state in _INVALID_STATES:
            return None
        try:
            val = float(state.state)
        except (ValueError, TypeError):
            return None

        unit = str(state.attributes.get("unit_of_measurement", "")).lower().strip()
        if unit in ("lx", "lux"):
            if is_night:
                return None
            if val >= 40000:
                return 10.0
            if val >= 15000:
                return 35.0
            if val >= 5000:
                return 65.0
            return 90.0
        if unit in ("w/m²", "w/m2"):
            if is_night:
                return None
            if val >= 500:
                return 10.0
            if val >= 250:
                return 35.0
            if val >= 100:
                return 65.0
            return 90.0
        return max(0.0, min(100.0, val))

    def build_export_metadata(self) -> dict[str, Any]:
        """Return full methodological specification metadata for scientific ledger export."""
        return {
            "entry_id": getattr(self.entry, "entry_id", None),
            "title": getattr(self.entry, "title", None),
            "integration_version": VERSION,
            "zambretti_formula_branch": "sas_esp_with_slow_front_and_storm_boost",
            "mslp_reduction": "pdas_geopotential_12h_mean_temp",
            "tide_compensation": "s2_semidiurnal_cos3_latitude",
            "sager_mode": "offline_5_factor_with_wind_evolution_and_sky_proxy",
            "use_sea_level": self.use_sea_level,
            "altitude_m": self.altitude,
            "latitude": self.latitude,
            "longitude": self.longitude,
            "sensors": {
                "pressure": self.pressure_id,
                "wind_direction": self.wind_id,
                "wind_speed": self.wind_speed_id,
                "temperature": self.temp_id,
                "humidity": self.humidity_id,
                "rain": getattr(self, "rain_id", None),
                "cloud": getattr(self, "cloud_id", None),
            },
        }

    def build_synoptic_summary(self) -> dict[str, Any]:
        """Build a structured synoptic summary suitable for HA Assist / LLM tools."""
        d = getattr(self, "data", None)
        now_dt = d.last_updated if (d and d.last_updated) else dt_util.utcnow()
        trajectory: list[dict[str, Any]] = []
        for hours in (24, 21, 18, 15, 12, 9, 6, 3, 0):
            ts = now_dt - datetime.timedelta(hours=hours)
            p_val = self._history_buffer.get_pressure_at(ts)
            if p_val is not None:
                trajectory.append(
                    {
                        "hours_ago": hours,
                        "timestamp": ts.isoformat(),
                        "pressure_hpa": round(p_val, 1),
                    }
                )

        if not d or not getattr(d, "available", False):
            return {
                "entry_id": getattr(self.entry, "entry_id", None),
                "title": getattr(self.entry, "title", None),
                "available": False,
                "pressure_trajectory_24h": trajectory,
            }

        wmo_desc = (
            WMO_TENDENCY_DESCRIPTIONS.get(d.wmo_tendency_code)
            if d.wmo_tendency_code is not None
            else None
        )
        return {
            "entry_id": getattr(self.entry, "entry_id", None),
            "title": getattr(self.entry, "title", None),
            "available": True,
            "timestamp": d.last_updated.isoformat() if d.last_updated else None,
            "pressure": {
                "sea_level_hpa": d.p_now,
                "station_hpa": d.raw_pressure,
                "delta_3h_hpa": d.delta_3h,
                "tide_adjusted_delta_3h_hpa": d.tide_adjusted_delta_3h,
                "change_24h_hpa": d.pressure_change_24h,
                "trend_label": d.trend_label,
                "trend_rate_3h": d.trend_rate_3h,
                "trend_r2": d.trend_r2,
                "wmo_tendency_code": d.wmo_tendency_code,
                "wmo_tendency_description": wmo_desc,
                "trajectory_24h": trajectory,
            },
            "wind": {
                "direction": d.wind_direction,
                "degrees": d.wind_degrees,
                "speed_ms": d.wind_speed,
                "evolution_6h": d.wind_evolution,
                "cyclone_bearing_deg": d.cyclone_bearing,
                "cyclone_direction": d.cyclone_direction,
            },
            "atmosphere": {
                "temperature_c": d.temperature if d.temperature_available else None,
                "apparent_temperature_c": d.apparent_temperature,
                "humidity_pct": d.humidity,
                "dew_point_c": d.dew_point,
                "cloud_base_m": d.cloud_base,
                "sky_state": d.sky_state,
                "barometric_stress_pct": d.barometric_stress,
                "rain": d.rain,
                "is_night": d.is_night,
            },
            "forecasts": {
                "zambretti": d.zambretti_state,
                "sager": d.sager_state,
                "sager_completeness": d.sager_completeness,
                "consensus": d.consensus_state,
                "model_divergence_pct": d.model_divergence,
                "confidence_pct": d.confidence,
                "precip_probability_pct": d.precip_probability,
                "snow_probability_pct": d.snow_probability,
                "fog_probability_pct": d.fog_probability,
                "horizons": {
                    "6h": {"state": d.zambretti_6h, "predicted_p_hpa": d.predicted_p_6h},
                    "12h": {"state": d.zambretti_12h, "predicted_p_hpa": d.predicted_p_12h},
                    "24h": {"state": d.zambretti_24h, "predicted_p_hpa": d.predicted_p_24h},
                },
            },
            "applicability_warnings": list(d.applicability_warnings),
            "verification": (
                self._ledger.summary()
                if hasattr(self, "_ledger") and hasattr(self._ledger, "summary")
                else None
            ),
        }

    async def _fetch_history_pressures(
        self,
        now: datetime.datetime | None = None,
        pressure_corrector: Callable[[float], float] | None = None,
    ) -> dict[int, float | None]:
        """Fetch pressure at 3, 6, 12, and 24 hours ago (buffer first, recorder fallback)."""
        if now is None:
            now = dt_util.utcnow()
        results: dict[int, float | None] = {}
        missing_hours: list[int] = []

        for hours in HISTORY_HOURS:
            p = self._history_buffer.get_pressure_at(now - datetime.timedelta(hours=hours))
            results[hours] = p
            if p is None:
                missing_hours.append(hours)

        # Fall back to the recorder whenever the buffer has holes (for example
        # after a Home Assistant restart), but throttle the queries so a sparse
        # sensor cannot hit the database on every five-minute poll.
        if missing_hours and self.pressure_id:
            last_fallback = self._last_history_fallback
            if last_fallback is None or now - last_fallback >= HISTORY_FALLBACK_INTERVAL:
                batch_results = await async_get_history_pressures_batch_from_recorder(
                    self.hass,
                    self.pressure_id,
                    missing_hours,
                    now,
                    pressure_corrector=pressure_corrector or self._create_pressure_corrector(),
                    buffer=self._history_buffer,
                    raw_buffer=self._raw_history_buffer,
                )
                for h, p in batch_results.items():
                    if p is not None:
                        results[h] = p
                self._last_history_fallback = now
                self._history_warmed = True

        return results


async def async_create_coordinator(
    hass: HomeAssistant, entry: ZambrettiConfigEntry
) -> ZambrettiSagerCoordinator:
    """Create coordinator and resolve altitude using Local-First strategy."""
    latitude = entry.options.get(CONF_LATITUDE, entry.data.get(CONF_LATITUDE))
    longitude = entry.options.get(CONF_LONGITUDE, entry.data.get(CONF_LONGITUDE))
    configured_elevation = entry.options.get(CONF_ELEVATION, entry.data.get(CONF_ELEVATION))
    if configured_elevation == 0 and latitude is not None and longitude is not None:
        # Older versions persisted 0.0 when HA home elevation defaulted to 0 m;
        # re-resolve once from coordinates (falls back to 0.0 if truly at sea level).
        configured_elevation = None

    altitude = await async_resolve_elevation(
        hass,
        latitude=latitude,
        longitude=longitude,
        configured_elevation=configured_elevation,
        fallback_elevation=getattr(getattr(hass, "config", None), "elevation", None),
    )

    if altitude is not None and entry.data.get(CONF_ELEVATION) != altitude:
        hass.config_entries.async_update_entry(entry, data={**entry.data, CONF_ELEVATION: altitude})

    coordinator = ZambrettiSagerCoordinator(hass, entry, altitude)
    await coordinator.async_config_entry_first_refresh()
    return coordinator
