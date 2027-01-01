# Sensors & Entities

Each configured station creates **27 entities** grouped under a single **Service** device (named after your pressure sensor's `friendly_name`, or `Weather Station`):

- **1** `weather` entity
- **15** primary `sensor` entities
- **7** diagnostic `sensor` entities (`EntityCategory.DIAGNOSTIC`)
- **4** alert `binary_sensor` entities

> Exact entity IDs depend on your device name and Home Assistant language. Check **Settings → Devices & Services → Zambretti and Sager** to inspect all entities for your station.

---

## Weather Entity (1)

| Entity | Domain | Condition / Units | Description |
|---|---|---|---|
| **Weather Station** | `weather` | HA conditions (`sunny`, `clear-night`, `partlycloudy`, `cloudy`, `rainy`, `snowy`, `snowy-rainy`, `fog`, `lightning-rainy`) · `°C`, `hPa`, `%`, `m/s` | Native Home Assistant `WeatherEntity` supporting `FORECAST_HOURLY` (`+6h`, `+12h`, `+24h`) and `FORECAST_DAILY` (`+24h`) via `weather.get_forecasts`. Exposes `native_temperature`, `native_apparent_temperature`, `native_dew_point`, `native_pressure`, `native_humidity`, `native_wind_speed`, and `wind_bearing`. |

### Weather condition resolution (`weather.py`)
1. Maps consensus state (`consensus_state or zambretti_state`) to a base HA condition (`sunny` becomes `clear-night` when `is_night` is true).
2. Upgrades `rainy`/`lightning-rainy` to `snowy` (`T ≤ 1.0 °C` or `snow_probability ≥ 60%`) or `snowy-rainy` (`T < 3.5 °C` and `snow_probability ≥ 25%`).
3. Upgrades non-wet conditions to `fog` when `fog_probability ≥ 70%`.
4. **Low-cloud stratus override** (current condition only): upgrades `sunny`/`clear-night` to `cloudy` when `RH ≥ 85%` and `cloud_base ≤ 400 m`, or `partlycloudy` when `RH ≥ 75%` and `cloud_base ≤ 700 m`.
5. Hourly/daily forecasts compute per-horizon `is_night` (via `sun.sun` `next_rising`/`next_setting`) and per-horizon `precipitation_probability`.

---

## Primary Sensors (15)

| Sensor | Translation Key | Device Class / Unit | Description |
|---|---|---|---|
| **Zambretti Forecast** | `zambretti_forecast` | `enum` (27 states) | Current Zambretti weather prediction for the next ~12h, plus observation/consensus/synoptic attributes and `pressure_sensor`. |
| **Sager Forecast** | `sager_forecast` | `enum` (11 states) | Offline 5-factor Sager Weathercaster forecast (baseline-adjusted pressure zone + tide-compensated 3h trend + wind quadrant + 6h wind evolution + sky state). Attrs: `wind_evolution`, `sky_state`, `sager_completeness`. |
| **Zambretti Forecast 6h** | `zambretti_forecast_6h` | `enum` (27 states) | `+6h` extrapolated Zambretti state; attribute `predicted_pressure_hpa`. |
| **Zambretti Forecast 12h** | `zambretti_forecast_12h` | `enum` (27 states) | `+12h` extrapolated Zambretti state; attribute `predicted_pressure_hpa`. |
| **Zambretti Forecast 24h** | `zambretti_forecast_24h` | `enum` (27 states) | `+24h` extrapolated Zambretti state; attribute `predicted_pressure_hpa`. |
| **Sea Level Pressure** | `sea_level_pressure` | `atmospheric_pressure` (`hPa`) | Temperature-compensated sea-level pressure (or raw pressure when MSLP correction is disabled/bypassed). |
| **Pressure Trend (3h)** | `pressure_trend_3h` | `pressure` (`hPa`) | Temperature-compensated sea-level pressure change over the last 3 hours (`ΔP_3h`). |
| **Pressure Change (24h)** | `pressure_change_24h` | `pressure` (`hPa`) | Temperature-compensated sea-level pressure change over the last 24 hours (`ΔP_24h`). |
| **Precipitation Probability** | `precipitation_probability` | `%` (`0–100`) | Estimated 0–12h precipitation probability from pressure, 3h trend, humidity, dew-point spread, wind speed, and `precip_bias`. |
| **Snow Probability** | `snow_probability` | `%` (`0–100`) | Likelihood precipitation falls as snow (`Unavailable` if no temperature sensor is configured). |
| **Fog Probability** | `fog_probability` | `%` (`0–100`) | Fog likelihood from humidity, dew-point spread, wind speed, and nighttime (`Unavailable` if temp/humidity missing). |
| **Apparent Temperature** | `apparent_temperature` | `temperature` (`°C`) | Feels-like temperature via Wind Chill (`T ≤ 10 °C`, wind `≥ 4.8 km/h`) or Rothfusz Heat Index (`T ≥ 26.7 °C`, `RH ≥ 40%`); `Unavailable` if no temperature sensor. |
| **Cloud Base (LCL)** | `cloud_base` | `distance` (`m`) | Estimated cumulus cloud base height via Espy's formula `125 × (T − T_dew)`; `Unavailable` if temp or humidity missing. |
| **Barometric Stress** | `barometric_stress` | `%` (`0–100`) | Biometeorological load index combining 3h pressure rate, 24h swing, and regression instability (`1 − R²`). |
| **Forecast Confidence** | `forecast_confidence` | `%` (`0–100`) | Data completeness, `R²`, inter-model agreement, pressure freshness, and plausibility score (quantized to 5% with 4% hysteresis). |

---

## Diagnostic Sensors (7)

All diagnostic sensors carry `EntityCategory.DIAGNOSTIC`:

| Sensor | Translation Key | Device Class / Unit | Description |
|---|---|---|---|
| **Station Pressure** | `station_pressure` | `atmospheric_pressure` (`hPa`) | Raw station pressure before sea-level reduction. |
| **WMO Pressure Tendency** | `wmo_tendency_code` | `0–8` (code) | WMO code table 0200 3-hour tendency characteristic; exposes `tendency` attribute. |
| **Model Divergence** | `model_divergence` | `%` (`0–100`) | Spread between Zambretti, Sager, and pressure regression severities (`0%` = full agreement). |
| **Forecast Accuracy (24h)** | `forecast_accuracy_24h` | `%` (`0–100`, initially `Unknown`) | Rolling weighted multi-horizon score over up to 60 verified forecasts. Attributes: `calibration_samples`, `adaptive_damping`, `mae_6h`/`12h`/`24h`, `skill_score_24h`, `rain_accuracy`, `rain_brier_score`, `rain_climatology_rate`, `rain_brier_skill_score`, `rain_roc_auc`, `storm_csi`, `storm_f1`, `morning_accuracy`, `non_morning_accuracy`. |
| **Last Forecast Hit** | `last_forecast_hit` | `enum` (`hit` / `miss`, initially `Unknown`) | Result of the latest verified forecast (`hit` when weighted score `≥ 0.5`). |
| **Adaptive Damping** | `adaptive_damping` | `0.45–0.85` (default `0.65`) | Self-calibrated damping exponent; attributes expose `calibration_samples`, `wind_factor`, `seasonal_factor`, `precip_bias`, `precip_scale`, and `pressure_bias`. |
| **Last Update** | `last_update` | `timestamp` | UTC timestamp of the latest successful forecast calculation. |

---

## Alert Binary Sensors (4)

| Binary Sensor | Translation Key | Device Class | Trigger Condition & Attributes |
|---|---|---|---|
| **Pressure Falling Rapidly** | `pressure_falling_rapidly` | `problem` | `delta_3h ≤ −falling_rapid_threshold` (default `1.6 hPa/3h`). Attrs: `delta_3h`, `threshold`. |
| **Storm Warning** | `storm_warning` | `safety` | `precip_probability ≥ storm_precip_threshold` (default `75%`) **and** (`delta_3h ≤ −falling_rapid_threshold` or consensus/Zambretti severity `≥ 4`). Attrs: `precipitation_probability`, `threshold`, `zambretti_state`, `consensus_state`. |
| **Frost Risk** | `frost_risk` | `cold` | `temperature ≤ frost_temp_threshold` (default `2.0 °C`); `Unknown` when no temperature sensor is configured. Attrs: `temperature`, `threshold`, `snow_probability`. |
| **Fog Risk** | `fog_risk` | `problem` | `humidity ≥ fog_humidity_threshold` (default `95.0%`) **and** `fog_probability ≥ 50%`; `Unknown` when temp/humidity missing. Attrs: `fog_probability`, `humidity`, `humidity_threshold`, `dew_point`. |

---

## Main sensor (`Zambretti Forecast`) attributes

`Zambretti Forecast` exposes full diagnostic telemetry (protected from Recorder DB bloat via `_unrecorded_attributes`):

| Attribute | Description |
|---|---|
| `pressure_hpa` | Current sea-level (or configured) pressure (`hPa`) |
| `pressure_3h_ago` | Pressure 3 hours ago (`hPa`) |
| `pressure_delta_3h` | 3-hour pressure change (`hPa`) |
| `trend` | Human-readable trend (`↑↑ Rising Fast`, `↑ Rising`, `→ Steady`, `↓ Falling`, `↓↓ Falling Fast`) |
| `pressure_sensor` | Source barometer `entity_id` (used by the Lovelace card for history queries) |
| `station_pressure_hpa` | Raw station pressure (`hPa`, when available) |
| `pressure_6h_ago` / `pressure_12h_ago` / `pressure_24h_ago` | Historical pressures (`hPa`, when available) |
| `pressure_change_24h` | 24-hour pressure change (`hPa`, when available) |
| `trend_rate_3h` / `trend_r2` | 6-hour least-squares regression slope (`hPa/3h`) and `R²` |
| `tide_adjusted_delta_3h` | S₂ semi-diurnal tide-compensated 3-hour pressure delta (`hPa`) |
| `altitude_m` | Resolved station altitude (`m`) |
| `temperature` / `apparent_temperature` / `dew_point` | Temperatures in `°C` (when temperature/humidity configured) |
| `humidity_%` | Relative humidity (`%`, when configured) |
| `cloud_base_m` | LCL cloud base (`m`, when temperature & humidity configured) |
| `sky_state` | Synthesized Sager sky state (`clear` / `partly_cloudy` / `mostly_cloudy` / `overcast` / `precipitation`) |
| `barometric_stress` | Barometric stress index (`0–100%`) |
| `wind_direction` / `wind_degrees` / `wind_speed` | Compass string, bearing (`°`), and speed (`m/s`) |
| `wind_evolution` | 6-hour wind rotation (`backing` / `veering` / `steady` / `calm`) |
| `cyclone_bearing` / `cyclone_direction` | Estimated Buys Ballot bearing (`°`) and compass direction to approaching low-pressure center |
| `applicability_warnings` | List of active physical bounds warnings (`low_latitude`, `high_altitude`) |
| `consensus_state` / `model_divergence` / `confidence` | Ensemble consensus state, divergence (`%`), and confidence (`%`) |
| `wmo_tendency_code` | WMO code `0–8` |
| `rain` | Current boolean precipitation state (when rain sensor configured) |
| `is_night` | `true` when `sun.sun` elevation `< 0` |

---

## Zambretti Forecast States (32-point scale → 27 unique keys)

States are returned as translation keys and localized by Home Assistant and the card.

### Falling pressure (1–9)

| # | Key | English Label |
|---|---|---|
| 1 | `settled_fine` | Settled Fine |
| 2 | `fine_weather` | Fine Weather |
| 3 | `fine_becoming_less_settled` | Fine, Less Settled |
| 4 | `fairly_fine_showery_later` | Fine, Showers Later |
| 5 | `showery_becoming_more_unsettled` | Showery, Worsening |
| 6 | `unsettled_rain_later` | Unsettled, Rain Later |
| 7 | `rain_at_times_worse_later` | Rain, Worse Later |
| 8 | `rain_at_times_becoming_very_unsettled` | Rain, Very Unsettled |
| 9 | `stormy_much_rain` | Stormy, Heavy Rain |

### Steady pressure (10–19)

| # | Key | English Label |
|---|---|---|
| 10 | `settled_fine` | Settled Fine |
| 11 | `fine_weather` | Fine Weather |
| 12 | `fine_possibly_showers` | Fine, Possibly Showers |
| 13 | `fairly_fine_showers_likely` | Fine, Showers Likely |
| 14 | `showery_bright_intervals` | Showery, Bright Intervals |
| 15 | `changeable_some_rain` | Changeable, Some Rain |
| 16 | `unsettled_rain_at_times` | Unsettled, Rain at Times |
| 17 | `rain_at_frequent_intervals` | Frequent Rain |
| 18 | `very_unsettled_rain` | Very Unsettled, Rain |
| 19 | `stormy_much_rain` | Stormy, Heavy Rain |

### Rising pressure (20–32)

| # | Key | English Label |
|---|---|---|
| 20 | `settled_fine` | Settled Fine |
| 21 | `fine_weather` | Fine Weather |
| 22 | `becoming_fine` | Becoming Fine |
| 23 | `fairly_fine_improving` | Fine, Improving |
| 24 | `fairly_fine_possibly_showers_early` | Fine, Early Showers |
| 25 | `showery_early_improving` | Early Showers, Improving |
| 26 | `changeable_mending` | Changeable, Mending |
| 27 | `rather_unsettled_clearing_later` | Unsettled, Clearing Later |
| 28 | `unsettled_probably_improving` | Unsettled, Improving |
| 29 | `unsettled_short_fine_intervals` | Unsettled, Short Fine |
| 30 | `very_unsettled_finer_at_times` | Very Unsettled |
| 31 | `stormy_possibly_improving` | Stormy, May Improve |
| 32 | `stormy_much_rain` | Stormy, Heavy Rain |

*(Plus `stable` as a fallback state in `ZAMBRETTI_OPTIONS`.)*

---

## Sager Forecast States (11 keys)

| Key | English Label |
|---|---|
| `sager_fair_improving` | Fair, improving |
| `sager_fair_tending_to_deteriorate` | Fair, tending to deteriorate |
| `sager_fair_no_change` | Fair, no important change |
| `sager_unsettled_rain_likely` | Unsettled, rain likely |
| `sager_unsettled_probably_improving` | Unsettled, probably improving |
| `sager_unsettled_rain_at_times` | Unsettled, rain at times |
| `sager_changeable_becoming_fairer` | Changeable, becoming fairer |
| `sager_changeable_becoming_more_unsettled` | Changeable, more unsettled |
| `sager_variable_slowly_improving` | Variable, slowly improving |
| `sager_variable_slowly_deteriorating` | Variable, slowly deteriorating |
| `sager_variable_some_change` | Variable, some change |

---

## Device Triggers, Bus Events & Services

### Device triggers & bus events

| Trigger Type | Bus Event | Payload |
|---|---|---|
| `forecast_changed` | `zambretti_sager_forecast_changed` | `entry_id`, `old_state`, `new_state`, `trend_label`, `confidence` |
| `horizon_changed` | `zambretti_sager_forecast_horizon_changed` | `entry_id`, `changes` (`6h`, `12h`, `24h` old/new) |
| `pressure_drop` | `zambretti_sager_pressure_drop_alert` | `entry_id`, `pressure`, `delta_3h`, `threshold` |

### Services
- `zambretti_sager.reset_calibration` — optional `entry_id` field; clears stored ledger records and resets all 6 calibration parameters (`adaptive_damping`, `wind_factor`, `seasonal_factor`, `precip_bias`, `precip_scale`, `pressure_bias`).
- `zambretti_sager.export_ledger` (`SupportsResponse.ONLY`) — exports ledger records, summary metrics, and methodological metadata as `json` or `csv`.
- `zambretti_sager.get_synoptic_summary` (`SupportsResponse.ONLY`) — returns a structured JSON synoptic snapshot for Home Assistant Assist / local LLMs.

---

## Automation examples

Alert when weather deteriorates or a storm warning triggers:

```yaml
trigger:
  - platform: state
    entity_id: binary_sensor.weather_station_storm_warning
    to: "on"
action:
  - action: notify.mobile_app
    data:
      title: "Storm Warning"
      message: >
        Forecast: {{ states('sensor.weather_station_zambretti_forecast') }},
        Precipitation probability: {{ states('sensor.weather_station_precipitation_probability') }}%
```

React to the `zambretti_sager_pressure_drop_alert` bus event:

```yaml
trigger:
  - platform: event
    event_type: zambretti_sager_pressure_drop_alert
action:
  - action: notify.mobile_app
    data:
      message: "Rapid pressure drop: {{ trigger.event.data.delta_3h }} hPa/3h"
```
