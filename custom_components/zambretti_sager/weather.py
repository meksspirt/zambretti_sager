"""Weather platform for the Zambretti & Sager integration."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from homeassistant.components.weather import (
    Forecast,
    WeatherEntity,
    WeatherEntityFeature,
)
from homeassistant.const import UnitOfPressure, UnitOfSpeed, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util

from .algorithms import calculate_precipitation_probability
from .coordinator import ZambrettiConfigEntry, ZambrettiSagerCoordinator
from .entity import ZambrettiEntity

ZAMBRETTI_TO_CONDITION: dict[str, str] = {
    "settled_fine": "sunny",
    "fine_weather": "sunny",
    "fine_becoming_less_settled": "partlycloudy",
    "fairly_fine_showery_later": "rainy",
    "showery_becoming_more_unsettled": "rainy",
    "unsettled_rain_later": "rainy",
    "rain_at_times_worse_later": "rainy",
    "rain_at_times_becoming_very_unsettled": "rainy",
    "very_unsettled_rain": "rainy",
    "fine_possibly_showers": "partlycloudy",
    "fairly_fine_showers_likely": "rainy",
    "showery_bright_intervals": "cloudy",
    "changeable_some_rain": "rainy",
    "unsettled_rain_at_times": "rainy",
    "rain_at_frequent_intervals": "rainy",
    "stormy_much_rain": "lightning-rainy",
    "becoming_fine": "sunny",
    "fairly_fine_improving": "partlycloudy",
    "fairly_fine_possibly_showers_early": "partlycloudy",
    "showery_early_improving": "cloudy",
    "changeable_mending": "cloudy",
    "rather_unsettled_clearing_later": "cloudy",
    "unsettled_probably_improving": "cloudy",
    "unsettled_short_fine_intervals": "partlycloudy",
    "very_unsettled_finer_at_times": "rainy",
    "stormy_possibly_improving": "lightning-rainy",
    "stable": "sunny",
}


PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ZambrettiConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the Zambretti & Sager weather entity."""
    coordinator = entry.runtime_data
    async_add_entities([ZambrettiWeather(coordinator)])


class ZambrettiWeather(ZambrettiEntity, WeatherEntity):
    """Weather entity that exposes Zambretti forecasts to HA's native weather card."""

    _attr_translation_key = "weather_station"
    _attr_name = None
    _attr_native_temperature_unit = UnitOfTemperature.CELSIUS
    _attr_native_pressure_unit = UnitOfPressure.HPA
    _attr_native_wind_speed_unit = UnitOfSpeed.METERS_PER_SECOND
    _attr_supported_features = (
        WeatherEntityFeature.FORECAST_HOURLY | WeatherEntityFeature.FORECAST_DAILY
    )

    def __init__(self, coordinator: ZambrettiSagerCoordinator) -> None:
        """Initialize the weather entity."""
        super().__init__(coordinator, "weather")

    def _resolve_condition(
        self,
        state: str | None,
        *,
        is_night: bool = False,
        apply_local_cloud: bool = True,
    ) -> str | None:
        """Map a Zambretti state to a Home Assistant weather condition."""
        d = self.data
        if not d or not state:
            return None
        cond = ZAMBRETTI_TO_CONDITION.get(state)
        if cond == "sunny" and is_night:
            cond = "clear-night"
        if cond in ("rainy", "lightning-rainy") and d.temperature_available:
            if d.temperature <= 1.0 or (
                d.snow_probability is not None and d.snow_probability >= 60
            ):
                return "snowy"
            if d.temperature < 3.5 and d.snow_probability is not None and d.snow_probability >= 25:
                return "snowy-rainy"
        if (
            cond in ("sunny", "clear-night", "partlycloudy", "cloudy")
            and d.fog_probability is not None
            and d.fog_probability >= 70
        ):
            return "fog"
        if (
            apply_local_cloud
            and cond in ("sunny", "clear-night")
            and d.humidity is not None
            and d.cloud_base is not None
        ):
            if d.humidity >= 85.0 and d.cloud_base <= 400:
                return "cloudy"
            if d.humidity >= 75.0 and d.cloud_base <= 700:
                return "partlycloudy"
        return cond

    @property
    def condition(self) -> str | None:
        """Return the current weather condition from the consensus state."""
        d = self.data
        if not d or not d.available:
            return None
        return self._resolve_condition(
            d.consensus_state or d.zambretti_state,
            is_night=d.is_night,
        )

    @property
    def native_dew_point(self) -> float | None:
        """Return the current dew point temperature."""
        d = self.data
        return d.dew_point if d else None

    @property
    def native_apparent_temperature(self) -> float | None:
        """Return the current apparent ("feels like") temperature."""
        d = self.data
        return d.apparent_temperature if d else None

    @property
    def native_temperature(self) -> float | None:
        """Return the current temperature, or None when no sensor is configured."""
        d = self.data
        if not d or not d.temperature_available:
            return None
        return d.temperature

    @property
    def native_pressure(self) -> float | None:
        """Return the current sea-level corrected pressure."""
        d = self.data
        if not d or d.p_now is None:
            return None
        return d.p_now

    @property
    def native_humidity(self) -> float | None:
        """Return the current relative humidity."""
        d = self.data
        return d.humidity if d else None

    @property
    def native_wind_speed(self) -> float | None:
        """Return the current wind speed."""
        d = self.data
        return d.wind_speed if d else None

    @property
    def wind_bearing(self) -> float | None:
        """Return the current wind bearing in degrees."""
        d = self.data
        return d.wind_degrees if d else None

    async def async_forecast_hourly(self) -> list[Forecast] | None:
        """Return the short-term hourly forecast (+6h, +12h, +24h)."""
        d = self.data
        if not d or not d.available or d.p_now is None:
            return None
        return self._build_forecast(
            [
                (6, d.zambretti_6h, d.predicted_p_6h),
                (12, d.zambretti_12h, d.predicted_p_12h),
                (24, d.zambretti_24h, d.predicted_p_24h),
            ]
        )

    async def async_forecast_daily(self) -> list[Forecast] | None:
        """Return the 24-hour ahead daily forecast."""
        d = self.data
        if not d or not d.available or d.p_now is None:
            return None
        return self._build_forecast(
            [
                (24, d.zambretti_24h, d.predicted_p_24h),
            ]
        )

    def _is_night_at(self, target_dt: datetime, now: datetime) -> bool:
        """Estimate whether ``target_dt`` falls at night using sun.sun rising/setting times."""
        hass = getattr(self, "hass", None) or getattr(self.coordinator, "hass", None)
        sun_state = hass.states.get("sun.sun") if hass is not None else None
        if not sun_state:
            return False

        next_rising_raw = sun_state.attributes.get("next_rising")
        next_setting_raw = sun_state.attributes.get("next_setting")
        if not isinstance(next_rising_raw, str) or not isinstance(next_setting_raw, str):
            return False

        try:
            next_rising = datetime.fromisoformat(next_rising_raw)
            next_setting = datetime.fromisoformat(next_setting_raw)
        except (ValueError, TypeError):
            return False

        if next_rising.tzinfo is None:
            next_rising = next_rising.replace(tzinfo=UTC)
        if next_setting.tzinfo is None:
            next_setting = next_setting.replace(tzinfo=UTC)

        offset_s = (target_dt - now).total_seconds() % 86400.0
        t_mod = now + timedelta(seconds=offset_s)

        if next_setting < next_rising:
            return next_setting <= t_mod < next_rising
        return t_mod < next_rising or t_mod >= next_setting

    def _build_forecast(
        self, forecast_defs: list[tuple[int, str | None, float | None]]
    ) -> list[Forecast] | None:
        """Build Forecast objects for the requested horizons."""
        d = self.data
        if not d or not d.available or d.p_now is None:
            return None

        now = dt_util.utcnow()
        items: list[Forecast] = []

        for hours, state, p_pred in forecast_defs:
            forecast_dt = now + timedelta(hours=hours)
            cond = self._resolve_condition(
                state,
                is_night=self._is_night_at(forecast_dt, now),
                apply_local_cloud=False,
            )
            forecast_time = forecast_dt.isoformat()

            precip_prob = d.precip_probability
            if p_pred is not None and d.p_now is not None:
                horizon_delta_3h = (p_pred - d.p_now) / (hours / 3.0)
                precip_prob = calculate_precipitation_probability(
                    p_pred,
                    horizon_delta_3h,
                    d.humidity,
                    temperature=d.temperature if d.temperature_available else None,
                    wind_speed=d.wind_speed,
                    precip_bias=d.precip_bias,
                )

            forecast_dict: dict = {
                "datetime": forecast_time,
                "condition": cond,
                "native_pressure": p_pred,
            }
            if d.temperature_available:
                forecast_dict["native_temperature"] = d.temperature
            if precip_prob is not None:
                forecast_dict["precipitation_probability"] = precip_prob
            if d.wind_speed is not None:
                forecast_dict["wind_speed"] = d.wind_speed
            if d.wind_degrees is not None:
                forecast_dict["wind_bearing"] = d.wind_degrees

            items.append(Forecast(**forecast_dict))

        return items
