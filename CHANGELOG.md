# Changelog

## [2.6.1] - 2027-01-01

### Bug Fixes
- **Sustained-front trend propagation (`forecast_engine.py`, `algorithms.py`)**: Passed `delta_6h` and `trend_r2` into the regression model (`regression_state`) and propagated effective 6-hour changes (`round(2.0 * rate, 2)`) and `trend_r2` into `+6h`, `+12h`, and `+24h` Zambretti horizon calculations in `calculate_extrapolations()`. Prevents sustained falling/rising fronts from slipping into the steady Zambretti branch (e.g. predicting `Fairly Fine` / `Showery, Bright Intervals` during a `-9 hPa/24h` drop) and removes artificial `model_divergence` spikes.
- Bumped bundled Lovelace card and editor version to `v2.6.1`.

## [2.6.0] - 2027-01-01

### Full Offline 5-Factor Sager, Barometric Physics, Scientific Ledger & Assist Tools

#### 1. Full Offline 5-Factor Sager & Dynamic Ensemble (`history.py`, `algorithms.py`, `config_flow.py`, `coordinator.py`)
- Added `WindHistoryBuffer` (7-hour rolling buffer) to classify 6-hour wind evolution (`backing`, `veering`, `steady`, `calm`) with North wrap-around (`350° → 20°`, `10° → 340°`) handling and Recorder warm-up.
- Added `classify_sky_state()` synthesizing sky state (`clear`, `partly_cloudy`, `mostly_cloudy`, `overcast`, `precipitation`) from `rain`, `humidity`, `cloud_base` (LCL), `fog_probability`, and an optional new `cloud_sensor` (`%`, daytime `lx`/`lux`, or `W/m²`).
- Upgraded `calculate_sager_forecast()` with hemisphere-aware `backing`/`veering` rules, sky state refinements, bounded `station_baseline` offset (`±10 hPa`), and finer pressure band adjustments (`> 1028 hPa`, `< 995 hPa`).
- Added `calculate_sager_completeness()` (`0.25–1.0`) and dynamic ensemble weights in `calculate_consensus_forecast()` (up to `0.45` Sager weight when full offline inputs are available).

#### 2. Zambretti & Barometric Physics (`pressure_util.py`, `algorithms.py`, `history.py`, `coordinator.py`)
- Upgraded MSLP reduction in `calculate_sea_level_pressure()` to the **PDAS / WMO standard atmosphere** with geopotential height `H = (R_e · h) / (R_e + h)` and exponent `5.255877`, fed by a new 12-hour rolling mean `TemperatureHistoryBuffer` to eliminate diurnal MSLP breathing.
- Added **S₂ semi-diurnal barometric tide compensation** (`calculate_semidiurnal_tide_hpa()`, `calculate_tide_adjusted_delta_3h()`) using `A(φ) = 1.16 · cos³(φ)` peaking at 10:00 / 22:00 local solar time.
- Added `classify_zambretti_trend()` with sustained **slow-front detection** over 6 hours (`R² ≥ 0.5`), threshold hysteresis (`±1.3 / ±1.6 hPa/3h`), and **severe drop storm boost** (`≤ −3.5` and `≤ −5.0 hPa/3h`).
- Preserved rear-of-cyclone precipitation probability when rain persists, wind backs/approaches, or `RH ≥ 85%` without clearing winds.
- Added physical applicability penalties and `applicability_warnings` (`low_latitude` for `|lat| < 25°`, `high_altitude` for `altitude > 1000 m`) in `calculate_forecast_confidence()`.

#### 3. SimplyWatch-Grade Verification Metrics & Online Calibration (`ledger.py`)
- Added `rain_climatology_rate`, **`rain_brier_skill_score`** (`1 − BS / BS_clim`), exact **`rain_roc_auc`** (Mann-Whitney U), **`storm_csi`**, and **`storm_f1`**.
- Added **`morning_accuracy`** (`07:30–10:30` local solar window centered on `09:00`) vs **`non_morning_accuracy`**.
- Added 6th calibration parameter **`precip_scale`** (`0.55–1.25`, step `0.03`) tuned via online Platt-style Brier-loss minimization alongside widened `precip_bias` (`±25%`).
- Added **`zambretti_sager.export_ledger`** (`SupportsResponse.ONLY`) returning JSON or CSV with full methodological specification metadata.

#### 4. HA Assist / LLM Synoptic Summary & Buys Ballot Cyclone Bearing (`__init__.py`, `services.yaml`, `sensor.py`, `diagnostics.py`, `translations/`)
- Added `calculate_cyclone_bearing()` (Buys Ballot's law, hemisphere-aware) exposed via attributes and diagnostics.
- Added **`zambretti_sager.get_synoptic_summary`** (`SupportsResponse.ONLY`) returning a structured JSON snapshot with 24h pressure trajectory, WMO tendency description, wind evolution, cyclone bearing, atmosphere/comfort metrics, forecasts, applicability warnings, and full ledger metrics.
- Exposed new telemetry via conditional unrecorded attributes on existing sensors (keeping the 22-sensor layout intact) and updated `strings.json` and all 21 locale files with 100% key parity.
- Bumped bundled Lovelace card and editor version to `v2.6.0`.

## [2.5.2] - 2026-12-26

### HACS Validation
- Added `"categories": ["weather_alerts.forecasts"]` to `manifest.json` (in hassfest alphabetical order) to resolve the HACS `integration_categories` warning.

## [2.5.1] - 2026-12-16

### Forecast Accuracy & Precipitation Verification Fixes
- **Weighted multi-horizon forecast accuracy (`ledger.py`)**: Replaced the strict 24h-only `pressure AND rain` binary scoring with a weighted multi-horizon score (`+6h` ±2.5 hPa = 30%, `+12h` ±3.5 hPa = 30%, `+24h` ±4.0–5.0 hPa = 20%, precipitation = 20%), with automatic retroactive re-scoring on load and `last_forecast_hit` based on `score >= 0.5`.
- **12-hour precipitation verification window (`ledger.py`)**: Aligned `async_observe_rain()` with the 0–12h validity horizon of `calculate_precipitation_probability()` and prevented T+24h verification from overwriting a closed 12h dry window.
- **All-precipitation sensor selection & trace noise filter (`config_flow.py`, `coordinator.py`)**: Removed the restrictive `device_class` filter from `RAIN_SENSOR_SELECTOR` so enum/string sensors like `sensor.openweathermap_precipitation_kind` (covering both rain and snow) are selectable in the UI, and added a trace intensity filter (`>= 0.2 mm/h` / `>= 0.008 in/h`) for `precipitation_intensity` sensors.
- **Calmer `pressure_bias` calibration (`ledger.py`)**: Reduced `PRESSURE_BIAS_STEP` to `0.1 hPa`, tightened bounds to `[-2.0, +2.0] hPa`, and added gentle decay toward `0.0` on accurate forecasts so bias no longer chases synoptic waves.

> **Upgrade Note**: If you configured a liquid-only rain sensor (such as `sensor.openweathermap_rain_intensity`), switch to a combined rain+snow sensor (such as `sensor.openweathermap_precipitation_kind`) in integration options and run `zambretti_sager.reset_calibration`.

## [2.5.0] - 2026-12-04

### Forecast Accuracy, Self-Calibration & Home Assistant Stability Overhaul

#### 1. Pressure Extrapolation & History Resolution (`algorithms.py`, `history.py`, `coordinator.py`)
- **What was done**:
  - Replaced noisy 3-hour rate extrapolation with a multi-window blend (12h/6h/regression/3h) and exponential synoptic decay (`τ = 20 · α` hours), applied `R²` confidence damping to **all** horizons (`+6h`, `+12h`, `+24h`), and replaced the hardcoded `1013.25 hPa` pull with gentle reversion toward the station's rolling baseline (without pulling down steady/rising anticyclones).
  - Added uniform 15-minute resampling in `linear_pressure_trend()` and bracketed step-hold / linear interpolation (up to 8h) in `PressureHistoryBuffer.get_pressure_at()` and Recorder batch queries.
  - Preserved raw Recorder fallback points in `_raw_history_buffer` and eliminated unnecessary 5-minute `_history_buffer` rebuilds when MSLP correction is disabled or outdoor temperature changes `< 0.5 °C`.
- **Why**: Integer-precision barometers (1 hPa step) and Home Assistant Recorder's change-only storage caused missing `p_6h`/`p_12h`/`p_24h` points during steady weather, burst-skewed regression slopes, and negative Skill Score on `+6h` (`-24.4%`) and `+12h` (`-12.3%`).
- **Impact**: On 14 days of real Home Assistant data, pressure forecast Skill Score vs persistence improved from **`-24.4% / -12.3% / +3.4%`** to **`+24.2% / +28.7% / +25.0%`** (`+6h` MAE `1.02 hPa`, `+12h` MAE `1.81 hPa`, `+24h` MAE `3.60 hPa`), while eliminating recurring Recorder fallback queries.

#### 2. Low-Cloud Stratus Detection & Precipitation Tuning (`weather.py`, `algorithms.py`)
- **What was done**:
  - Added LCL (`cloud_base`) + relative humidity stratus override in `ZambrettiWeather._resolve_condition()` for the current condition (`sunny`/`clear-night` → `cloudy` when `RH ≥ 85%` and `LCL ≤ 400 m`; → `partlycloudy` when `RH ≥ 75%` and `LCL ≤ 700 m`, keeping `fog` priority at `fog_probability ≥ 70%`).
  - Added per-horizon `is_night` calculation in `async_forecast_hourly()` using `sun.sun` `next_rising`/`next_setting`.
  - Tuned `calculate_precipitation_probability()` to reduce rain probability more realistically during rising pressure and rear-of-cyclone clearing.
- **Why**: Classical Zambretti misclassifies high-pressure winter inversion overcast as `sunny`/`clear-night`, and hourly forecasts previously hardcoded `is_night=False`.
- **Impact**: Exact condition agreement with OpenWeatherMap over 14 days increased from **`10.2%` to `29.9%`**, and coarse agreement (clear / cloudy / fog / wet) rose from **`15.0%` to `61.7%`** with zero external API calls.

#### 3. Closed-Loop Self-Calibration & Honest Metrics (`ledger.py`, `sensor.py`, `diagnostics.py`)
- **What was done**:
  - Fixed the open-loop calibration bug where `wind_factor` and `seasonal_factor` drifted to bounds from `pressure_diff`; they now adapt strictly from observed weather/rain truth (`rain_observed` or `actual_state`).
  - Replaced sign-only `damping` stepping with weighted RMSE minimization (`_damping_loss`) across recent verified forecasts, and tightened `_evaluate_pressure_hit()` (`4.0–5.0 hPa` tolerance).
  - Added separated verification metrics (`mae_6h`, `mae_12h`, `mae_24h`, `skill_score_24h`, `rain_accuracy`, `rain_brier_score`, `station_baseline`) to `ForecastLedger`, `forecast_accuracy_24h` attributes, and diagnostics.
- **Why**: Without a rain sensor, `wind_factor` drifted to its `1.75` ceiling while inflated hit tolerances masked real pressure errors.
- **Impact**: Calibration factors remain physically stable and self-tuning now directly minimizes pressure RMSE and exposes transparent accuracy metrics.

#### 4. Recorder Optimization, Outage Resilience & Bug Fixes (`coordinator.py`, `config_flow.py`, `sensor.py`, `frontend_src/`)
- **What was done**:
  - Switched `_pressure_age_seconds()` to prefer `last_reported` over `last_updated`, added 5% rounding + `4%` hysteresis to `forecast_confidence`, and added `pressure_bias` & `adaptive_damping` to `_unrecorded_attributes`.
  - Added a 15-minute `PRESSURE_UNAVAILABLE_GRACE` period in the coordinator to hold the last valid snapshot during brief sensor dropouts.
  - Added `precipitation_intensity` to `RAIN_SENSOR_SELECTOR` and string precipitation support (`"None"`, `"Rain"`, `"Snow"`, `"Rain and Snow"`, etc.) in `_get_rain()`.
  - Fixed `_get_wind_speed()` fallback on `wind_id` so it never parses wind direction degrees (`state.state`) as wind speed in m/s.
  - Updated `sea_level_pressure` and `station_pressure` to `SensorDeviceClass.ATMOSPHERIC_PRESSURE`, synced `const.VERSION` / `package.json` / card bundle to `2.5.0`, and moved `*.src.js` & `zambretti-card-i18n.js` out of `custom_components/zambretti_sager/frontend/` into `frontend_src/`.
- **Why**: Eliminates ~160/day confidence churn writes to Recorder, prevents 27 entities from flipping `unavailable` on 4-second Wi-Fi/ESPHome blips, enables OWM rain sensors in UI setup, and slims down the served frontend directory.
- **Impact**: Dramatically lower Recorder DB churn, near-zero false entity unavailability, and a cleaner, lighter HACS package.

> **Upgrade Note**: After updating, run the `zambretti_sager.reset_calibration` service once to clear any pre-2.5.0 drifted `wind_factor` / `damping` values, and optionally select `sensor.openweathermap_rain_intensity` or `sensor.openweathermap_precipitation_kind` as your Rain Sensor in integration options.

## [2.4.1] - 2026-11-28

### Bug Fixes
- **Pressure watcher refresh**: Schedule `self.async_request_refresh()` via `self.hass.async_create_task(...)` inside `_on_pressure_state_change` so that recovering a pressure sensor from `unavailable` triggers an immediate forecast refresh without raising a `RuntimeWarning` (`coroutine 'DataUpdateCoordinator.async_request_refresh' was never awaited`).

## [2.3.2] - 2026-11-17

### Complete 21-Locale Card Localization
- **Pressure trend badge**: Localized `Rising Fast`, `Rising`, `Steady`, `Falling`, and `Falling Fast` across all 21 supported languages.
- **Wind compass & speed units**: Localized 16-point compass directions (`N`, `NNE`, …, `NNW`) and wind speed units (`km/h`, `m/s`, `mph`, `kn`) across all 21 languages.
- **Timeline & 24h chart**: Localized `Trend` / `24h` section headers, pressure unit (`hPa` / `гПа`), and `precip %` legend label in the 24-hour history chart.

## [2.3.1] - 2026-11-17

### Lovelace Card Readability, Sensor Availability & Auto Elevation Migration
- **Card typography & Tile mode layout (`zambretti-weather-card`)**:
  - Increased font sizes across Standard, Tile, and Vintage modes (and raised compact scale factor from `0.82` to `0.90`).
  - Removed text truncation (`...`) in Tile headers/subtitles and allowed 2-line wrapping in `TREND` timeline labels so longer Russian and multi-word translations fit cleanly.
  - Unified Tile header styling with `<ha-card>` by removing its nested card border/background/shadow, eliminating the visual seam above `TREND` and `24H` sections.
- **Ledger diagnostic sensors (`forecast_accuracy_24h`, `last_forecast_hit`)**:
  - Removed `available_fn` so both sensors report `Unknown` (with diagnostic attributes `calibration_samples` and `adaptive_damping` still accessible) instead of `Unavailable` during the initial 24-hour verification window.
- **Automatic legacy `0.0 m` elevation migration**:
  - `async_create_coordinator` now automatically re-resolves `CONF_ELEVATION == 0` from station coordinates on startup when coordinates are present, so stations upgraded from pre-2.3.0 versions get accurate sea-level pressure correction without manual reconfiguration.
- **Documentation**:
  - Expanded `README.md` (`Entities Created`) with full descriptions, units, and value ranges for all 22 sensors, 4 binary sensors, and the `weather` entity.

## [2.3.0] - 2026-11-17

### Apparent Temperature, Cloud Base, Barometric Stress & Calibration Overhaul

#### New sensors and services
- **`apparent_temperature`**: Wind Chill (≤ 10 °C) and Rothfusz Heat Index (≥ 26.7 °C) sensor, also exposed as `native_apparent_temperature` on the `weather` entity.
- **`cloud_base`**: Estimated cumulus cloud base height (LCL, meters) via Espy's formula `125 × (T − T_dew)`.
- **`barometric_stress`**: Biometeorological pressure-stress index (0–100%) combining 3h rate, 24h swing, and trend instability (`1 - R²`).
- **`zambretti_sager.reset_calibration` service**: Resets verification history and restores all adaptive calibration factors cleanly from Home Assistant automations or Developer Tools.

#### Adaptive calibration & verification upgrades
- **Full station calibration**: In addition to trend `damping`, the ledger now calibrates `wind_factor`, `seasonal_factor`, and `precip_bias` after `CALIBRATION_MIN_SAMPLES = 3` verified records, feeding back into Zambretti, extrapolations, and precipitation probability.
- **Sign-aware trend damping**: Trend reversals within 24 hours reduce `damping` instead of inflating it.
- **Windowed rain verification**: `ForecastLedger.async_observe_rain()` tracks rain across the entire 24-hour window rather than only at `T+24h`, and verification no longer compares against a future forecast state.

#### Lovelace card (`zambretti-weather-card` v2.3.0)
- Added auto-discovery and UI badges across all 3 card styles (`modern`, `vintage`, `tile`) for active weather alerts, forecast confidence & consensus divergence, snow/fog probabilities, dew point, predicted horizon pressures (`6h`/`12h`/`24h`), and 24h verification/calibration (`forecast_accuracy_24h`, `last_forecast_hit`, `α`), with toggle switches in the visual editor and 21-language i18n.

#### Bug fixes & localization
- Eliminated false pressure trends caused by diurnal outdoor temperature swings by re-normalizing raw historical pressure to current temperature.
- Fixed elevation lookup skipping external API when Home Assistant's default elevation is `0 m`.
- Cumulative rain sensors (`total` / `total_increasing`) now detect active rain by positive delta rather than `value > 0`.
- Zambretti falling-pressure index `9` now maps to `stormy_much_rain` (severity 5); WMO tendency codes `1` and `6` no longer misclassify trend reversals; `calculate_fog_probability` incorporates `is_night` and reaches 90–100% on saturation.
- `weather` entity now exposes `snowy`, `snowy-rainy`, `fog`, `native_dew_point`, `native_apparent_temperature`, and per-horizon `precipitation_probability`.
- Fixed `_fog_risk` returning `False` instead of `None` without temp/humidity sensors, `WeatherSensor.available` bypassing `super().available`, and double reload on coordinate change in Options Flow.
- Restored legacy sensor class aliases in `sensor.py` and added `SensorDeviceClass.PRESSURE` to pressure delta sensors.
- Completed 21-language translations for all integration sensors, binary sensors, config/options fields, device automation triggers, and `reset_calibration` service.

---

## [2.2.0] - 2026-11-17

### Forecast Verification, Ensemble Consensus & Alerts

#### New sensors and binary sensors
- **Numeric sensors**: `sea_level_pressure`, `station_pressure`, `pressure_trend_3h`, `pressure_change_24h`, `wmo_tendency_code`, `forecast_confidence`, `model_divergence`, `snow_probability`, `fog_probability`, `forecast_accuracy_24h`, `last_forecast_hit`, and `adaptive_damping`.
- **Alert binary sensors**: `pressure_falling_rapidly`, `storm_warning`, `frost_risk`, and `fog_risk`, with thresholds configurable in the options flow.
- **Device triggers and bus events**: `zambretti_sager_forecast_changed`, `zambretti_sager_forecast_horizon_changed`, and `zambretti_sager_pressure_drop_alert` are now available in automations.

#### Forecasting improvements
- **Ensemble consensus**: Zambretti, Sager, and a least-squares regression model are blended by severity; disagreement is exposed as `model_divergence`.
- **Forecast confidence**: a 0–100% score combines data completeness, regression quality, model agreement, pressure freshness, and physical plausibility.
- **Dew-point refinement**: precipitation probability now accounts for the dew-point spread; new `snow_probability` and `fog_probability` outputs.
- **WMO tendency code**: 3-hour pressure tendency classified as WMO code 0–8.
- **Regression-smoothed extrapolations**: least-squares pressure rates replace noisy two-point rates for 6h/12h/24h horizons.

#### Self-verification and calibration
- **Persistent 24-hour ledger**: forecasts are recorded at most once every six hours, verified after 24 hours against pressure and an optional rain sensor, and scored as hit/miss.
- **Accuracy sensors**: `forecast_accuracy_24h` (rolling hit rate) and `last_forecast_hit`.
- **Adaptive calibration**: the extrapolation damping exponent self-tunes between 0.45 and 0.85 from verified outcomes.

#### Fixes
- The weather entity no longer reports a fake 15 °C when no temperature sensor is configured.
- Historical pressure no longer substitutes `p_6h`/`p_12h` with `p_3h`; only the 3-hour point may fall back to the current reading.
- Recorder fallback now fills buffer holes after restarts, throttled to one query every 15 minutes.
- Buffer and recorder history lookups share a single 20-minute tolerance.
- Pressure-triggered refreshes are throttled to at most once per 60 seconds.
- The wind-speed selector now filters by `device_class: wind_speed`.
- Removed obsolete compatibility sensor classes.
- History buffer de-duplicates identical timestamps.

#### Localization and documentation
- Added all new keys to `strings.json` and all 21 translation files (100% key parity).
- Updated README, info, and wiki documentation for the new sensors, thresholds, ledger, and calibration.

---

## [2.1.2] - 2026-11-16

### Fixes & Improvements

#### 🎨 Lovelace Card (`zambretti-weather-card`)
- **Full-Width Default & Auto Grid Height (`getGridOptions`)**: Updated `getGridOptions()` to default to `columns: 12`, `rows: "auto"`, and `min_columns: 6` across all card styles (including `tile`), preventing cramped 6-column truncation and vertical overlap with adjacent cards in Home Assistant Sections views.
- **Responsive Narrow Tile Layout**: Added container-query rules (`@container (max-width: 360px)` on `:host`) so `tile` mode wraps its header and text cleanly without ellipsis truncation if a user manually narrows the card to 6 columns.

## [2.1.1] — 2026-11-08

### Fixes & Distribution

#### 📦 HACS & Marketplace Direct Installation
- **Resolved Asset Download Timeouts**: Removed `zip_release` requirement from `hacs.json`. Reverted to standard Home Assistant / HACS git repository extraction to avoid download timeouts caused by ISP/firewall throttling and blocking of GitHub Releases CDN storage (`objects.githubusercontent.com`).

## [2.1.0] — 2026-11-08

### Home Assistant Integration Quality Scale & Lovelace Card Overhaul

#### 🏛️ Home Assistant Architecture & Quality Scale (Bronze → Platinum)
- **Hassfest & Manifest Compliance**: Strict alphabetical key ordering in `manifest.json`, defined `"integration_type": "service"`, `"iot_class": "calculated"`, and integration logger declarations.
- **Unified Entity Architecture (`entity.py`)**: Introduced `ZambrettiEntity` base class using `DeviceEntryType.SERVICE` with dynamic device naming derived from the configuration entry title or falling back to "Weather Station".
- **Modernized Weather Platform (`weather.py`)**: Removed deprecated public `forecast` property in compliance with Home Assistant 2024.x/2025.x+ deprecation notices; `async_forecast_hourly()` now provides 3 forecast horizons (+6h, +12h, +24h), while `async_forecast_daily()` returns a dedicated 24h daily summary to avoid duplicate date rows in standard Lovelace weather cards.
- **Enhanced Config & Options Flow**: Configuration entry titles are automatically derived from the pressure sensor's `friendly_name` attribute; updating coordinates via the options flow now cleanly clears and re-resolves cached elevation.
- **Resilient Coordinator & Translated Exceptions**: Explicit `config_entry` association with backward-compatible fallback for older HA cores; invalid non-numeric pressure states now raise translated `UpdateFailed(..., translation_key="invalid_pressure")` exceptions.
- **Robust Frontend Resource Management**: Idempotent frontend resource setup, enabled static path caching headers (`cache_headers=True`), and proper cancellation of pending Lovelace resource retry timers when entries are removed.
- **Full Icon System (`icons.json`)**: Added complete state-based MDI icons for all 27 Zambretti states, 11 Sager states, precipitation probability brackets (`0`, `1`, `40`, `75`), last update timestamp, and weather station entities.
- **Complete 21-Locale Localization**: Achieved 100% key parity between `strings.json` and all 21 translated language files in `translations/*.json`.
- **Test Suite & CI Coverage**: Expanded unit test suite to 117 tests covering integration lifecycle, translation parity, and coordinator fallbacks with ≥95% test coverage gate (`95.95%` total coverage) and clean `ruff` linting/formatting.

#### 🎨 Lovelace Card & Visual Editor Overhaul (`zambretti-weather-card`)
- **Interactive Entity Details (`hass-more-info`)**: Clicking or pressing `Enter`/`Space` on the main forecast, Sager badge, 6h/12h/24h extrapolation cells, precipitation gauge, wind chip, or barometer dial opens the native Home Assistant entity details dialog.
- **Unified Localization & Tree-Shaking**: Unified card and editor localization into a shared 21-language ESM module (`zambretti-card-i18n.js`) with tree-shaking support via `esbuild`.
- **Entity Registry Auto-Discovery**: Cards dynamically resolve sibling sensors using Home Assistant's `hass.entities` registry (matching platform, device ID, and translation keys) before falling back to entity ID slug prefixes.
- **Graceful Unavailable / Unknown States**: Cards and gauges cleanly display em dashes (`"—"`) and dim visual elements (`.is-unavailable`) when sensors are unavailable, eliminating erroneous defaults (e.g., fake 1013.2 hPa or 0% precipitation).
- **Editor Polish & Accessibility**: Replaced global preview window events with scoped `requestAnimationFrame`-throttled updates, added explicit form labeling, theme contrast variables, and a new `compact` layout toggle.
- **Optimized HACS Releases**: GitHub release workflow excludes intermediate sources (`*.src.js`) and generator scripts from release archives.

## [2.0.1] — 2026-10-24

### Security & Elevation Refinements (HACS Default Review)

#### 🛡️ Frontend Security & HTML Sanitization
- **Strict HTML Escaping**: Added `escapeHtml()` utility to both `zambretti-weather-card.js` and `zambretti-weather-card-editor.js`.
- **Escaped Template String Interpolations**: Sanitized all dynamic entity states, forecast labels, 3h trend labels, wind direction/speeds, precipitation indicators, and historical timeline labels before embedding into markup.
- **Safe CSSOM Background Assignment**: Replaced unescaped inline style interpolation for card backgrounds (`ha-card style="background:..."`) and editor preview swatches with direct CSSOM property assignments (`style.background`), eliminating XSS / markup injection risks.

#### 📍 Elevation Resolution via Coordinates
- **Documented Coordinates Lookup**: Updated `async_resolve_elevation()` to prioritize external Open-Elevation / Open-Meteo API lookup using map coordinates (`latitude`, `longitude`).
- **Graceful Fallback**: Home Assistant configured elevation (`hass.config.elevation`) is now utilized strictly as a fallback when coordinates are missing or external APIs are unreachable, ensuring users with default HA elevation (0 m) receive accurate elevation corrections for their physical station coordinates.

## [2.0.0] — 2026-10-20

### Major Release & Architectural Optimization

#### ⚡ Performance & Database Optimization (Home Assistant Recorder)
- **Eliminated Sensor Attribute Duplication**: Restricted high-frequency observation telemetry (pressure_hpa, wind_speed, wind_degrees, humidity_%, ltitude_m, is_night, etc.) strictly to the primary ZambrettiSensor entity.
- **Database Recorder Shielding**: Added _unrecorded_attributes to WeatherSensorBase, preventing unnecessary database bloat and disk writes in SQLite/MariaDB upon sensor micro-fluctuations.
- **Batched History Warming**: Implemented cached closure _create_pressure_corrector() during history warm-up, eliminating repeated temperature unit conversions and sea-level lookups for hundreds of historical data points.
- **Removed Redundant Force Updates**: Removed _attr_force_update = True from LastUpdateSensor.
- **Low-Frequency Event-Driven Logging**: Added clean INFO-level logging for forecast and barometric trend transitions while suppressing redundant per-poll entries, keeping Home Assistant logs clean and uncluttered.

#### 🌦️ Meteorological Algorithm Accuracy & Weather Platform
- **Non-Linear Synoptic Trend Damping**: Introduced synoptic trend deceleration $\Delta P(t) = \text{rate}_{3h} \cdot (t / 3)^{0.65}$ with physical bounding $[950..1060\text{ hPa}]$ for 12h and 24h barometric extrapolations, replacing erroneous linear runaway forecasts.
- **Southern Hemisphere Adaptation**: Implemented automatic meridional wind quadrant inversion (
ortherly $\leftrightarrow$ southerly) when latitude < 0, preserving meteorological accuracy of canonical Sager tables and Zambretti seasonal adjustments across both hemispheres.
- **Enhanced Weather Platform (weather.py)**: Added day/night condition adaptation (clear-night vs sunny) and enriched Forecast objects with precipitation_probability, wind_speed, and wind_bearing.

#### 🎨 Lovelace Card & Visual Editor Improvements
- **Fixed Vintage Needle Animation Reset**: Unified theme calculation (_computeThemeBg) between _render() and _patch(), preserving SVG needle transitions and preventing unnecessary Shadow DOM re-renders.
- **Multi-Station Support & Entity Selector**: Added interactive ha-entity-picker to the visual card editor for selecting the primary ntity_zambretti sensor with intelligent prefix matching (sensor.<station>_) across all sibling sensors.
- **Sea-Level Aligned 24h Pressure Graph**: Added unit normalization (
ormalizePressureToHpa) and sea-level delta offset alignment on the 24h history chart.
- **Full Localization**: Added multi-station entity selection labels for all 20 supported languages.

#### 🏛️ Home Assistant Quality Architecture
- **Declarative SensorEntityDescription**: Refactored sensor.py to declarative descriptions, cutting boilerplate in half while preserving 100% backward compatibility.
- **Unified Config Flow**: Unified schema generation between reconfigure and options flow, eliminating deprecated OptionsFlow.__init__ overrides.
- **Automatic Lovelace Resource Cleanup**: Added sync_remove_entry lifecycle hook to automatically deregister card resources when the integration is removed.
- **Expanded Test Suite**: Extended test coverage to 62 unit tests (100% passing).

## [1.9.94] — 2026-10-20

### Changed
- **Migration & HACS Inclusions**:
  - Transferred official repository and code ownership to `@meksspirt` ([meksspirt/zambretti_sager](https://github.com/meksspirt/zambretti_sager)).
  - Updated manifest metadata, documentation URLs, and HACS action validation categories.
  - Added repository topics and description for official HACS store inclusion.

## [1.9.93] — 2026-09-29

### Fixed
- **High Pressure Extrapolations Erroneously Predicting Storms (`stormy_much_rain`)**:
  - Fixed an index boundary overflow bug in `calculate_zambretti_index()` where high barometric pressure under rising or steady trends ($P \ge 1032$ hPa) calculated an index below the group's lower threshold (e.g. $185 - 0.16 \times 1036 = 19.24 \to 19$), which erroneously crossed into the lower group's most severe storm state (`19: stormy_much_rain` in Steady, or `9: very_unsettled_rain` in Falling).
  - Enforced strict group-specific clamping for all three Zambretti operational windows: Falling (`[1, 9]`), Steady (`[10, 19]`), and Rising (`[20, 32]`), ensuring high pressure strictly maps to fine weather (`settled_fine` / `fine_weather`) and prevents cross-group state pollution.
  - Normalized pressure change rates in `calculate_extrapolations()` to the standard 3-hour tendency rate ($hPa / 3h$) required by the Zambretti algorithm rather than passing multi-hour accumulated deltas against 3h thresholds.

## [1.9.92] — 2026-09-29

### Fixed
- **Frontend History Chart ReferenceError (`gid is not defined`)**:
  - Fixed a critical JavaScript runtime exception in `historyChart()` where gradient ID variable `gid` was undeclared, causing `ReferenceError: gid is not defined` whenever valid historical sensor points were loaded.
  - This resolves the `Configuration error` displayed on the dashboard card when 24h pressure history is fetched.

## [1.9.91] — 2026-09-29

### Fixed
- **Frontend Card History & Trend Recovery on Sensor Reconnection**:
  - Fixed a frontend throttle bug in `_scheduleHistoryFetch()` where a failed initial history query (e.g. while the barometric sensor was temporarily offline/unavailable) locked the card out of fetching history for 5 minutes. Reduced retry delay to 15 seconds when history data is missing, and trigger an immediate fetch whenever the forecast entity recovers from `unavailable`/`unknown`.
  - Added auto-discovery and fallback for `entity_pressure` so history pressure queries work seamlessly even if the entity attribute is temporarily omitted.
  - Automatically re-patch chart and trend timeline DOM in `_patch()` once historical WebSocket data arrives without requiring a full browser refresh.
  - Fixed interactive chart scrubbing (`_setupHistoryScrubbing`): corrected array property access (`this._historyPoints` array vs `.p`) and aligned scrubbing SVG dimensions/margins with `historyChart`.

## [1.9.90] — 2026-09-29

### Fixed
- **Historical Pressure Double Sea-Level Compensation ([#13](https://github.com/meksspirt/zambretti_sager/issues/13))**:
  - Fixed an issue where historical readings from `PressureHistoryBuffer` and recorder batch queries (which were already compensated to sea level upon buffer ingestion/warming) were erroneously passed through `_correct_history_pressure` and re-compensated a second time.
  - This eliminated artificial pressure inflation for past readings (`pressure_3h_ago`), incorrect extreme negative 3-hour barometric deltas, and erroneous storm/rain forecast triggers when sea-level compensation is enabled.
  - Added unit test reproducing Issue #13 and verifying that historical pressures and barometric deltas remain strictly accurate without double correction.

## [1.9.89] — 2026-09-21

### Added
- **Modular Architecture (SOLID Principles)**:
  - Extracted core mathematical models and forecasting algorithms into `algorithms.py`.
  - Extracted forecast calculation and extrapolation pipelines into `forecast_engine.py` (`ForecastEngine`).
  - Extracted historical pressure buffer management and binary search lookup into `history.py` (`HistoryBuffer`).
  - Extracted elevation API retrieval service with graceful multi-provider failover into `elevation.py` (`ElevationService`).
  - Extracted pressure unit detection and barometric hypsometric reduction into `pressure_util.py`.
- **Comprehensive Unit Test Suite**:
  - Added dedicated test suites for `algorithms.py`, `elevation.py`, `forecast_engine.py`, and `history.py` (47 unit tests total).
- **Frontend Accessibility (A11y)**:
  - Added explicit `role="img"` and localized descriptive `aria-label` attributes to dynamic weather icons, circular precipitation gauges, and SVG history charts.
  - Full native localization of card editor labels and helper text for Czech (CS), Swedish (SV), Danish (DA), Norwegian (NB), Hungarian (HU), and Turkish (TR).

### Optimized
- **Recorder Database Query Batching (Performance)**:
  - Replaced N+1 individual SQL queries during history buffer warming with a single batch `history.get_significant_states` call.
- **Sub-Millisecond History Lookups**:
  - Replaced linear $O(N)$ scanning with `bisect_right` binary search $O(\log N)$ on sorted history buffer timestamps.
- **Frontend Asset Loading & Code Splitting**:
  - Separated the visual card editor into `zambretti-weather-card-editor.js`, loaded asynchronously on demand only when editing the dashboard.
  - Configured `esbuild` minification reducing total JavaScript bundle size by over 40%.
- **Memory & Resource Cleanup**:
  - Removed orphaned `_historyTimer` intervals in frontend card lifecycle.

### Security
- **Local-First Privacy Hardening**:
  - Prioritized local station elevation from `hass.config.elevation`, completely avoiding external geolocation queries and protecting user GPS coordinates.
  - Modernized `aiohttp.ClientTimeout` configurations with strict connect/sock_read timeouts.

---

## [1.9.88] — 2026-08-30

### Fixed
- **Instant Frontend Static Path & Resource Registration** — Direct initialization of the Lovelace frontend static endpoint and resource registration in both `async_setup` and `async_setup_entry`, eliminating the `async_at_start` startup dependency and preventing 404 errors during dynamic reloads.

---

## [1.9.87] — 2026-08-30

### Improved
- **Vintage Barometer Readout Plaque & Dial Legibility** — Styled readout boxes as engraved brass maritime plaques with embossed golden lettering; applied deep dark mahogany radial backdrop by default; increased dial scale number contrast and enlarged weather arc titles for crisp legibility.

---

## [1.9.86] — 2026-08-30

### Improved
- **Tile Mode Readability & Contrast Redesign** — Added an ultra-readable glassmorphic dark-tinted backdrop with `backdrop-filter: blur(18px)` over auto-theme gradients; squircle icon badge; high-contrast dark glass trend capsule with pulsing indicator dot; and dedicated high-contrast chips for precipitation, wind, and pressure.

---

## [1.9.85] — 2026-08-30

### Fixed
- **Card Style Dropdown Option** — Restored the missing `"tile"` option (`"Компактна плитка (Tile / Mushroom)"`) inside `<select id="sel-card-style">` in the visual card editor.

---

## [1.9.84] — 2026-08-30

### Fixed
- **Self-Contained Card Bundle & UI Card Picker Registration** — Bundled all localization and widget logic into a single self-contained JS file without external import dependencies; guarded `customElements.define` against duplicate registrations; placed `window.customCards` at top level for instant detection in Lovelace "Add Card" search.

---

## [1.9.83] — 2026-08-30

### Fixed
- **Ukrainian Localization in Card Editor** — Provided complete native Ukrainian translations (`uk`) for all visual editor fields, labels, hints, and style selectors (replacing fallback inheritance from Russian).
- **Lovelace Duplicate Resource Auto-Cleanup** — Integration startup now cleans up any stale or unversioned duplicate Lovelace resource entries automatically to ensure instant browser cache invalidation.

---

## [1.9.82] — 2026-08-30

### Added
- **Tile / Mushroom Compact View Mode (`card_style: tile`)** — Minimalist 1×1 and 2×1 card layout optimized for mobile screens, Mushroom dashboards, and Apple Home style grid views with animated weather icon, Zambretti forecast title, trend delta pill (`↑ +1.4 hPa`), precip indicator, and pressure readout.
- **Interactive 24h History Chart Scrubbing** — Dynamic touch and mouse scrubbing on the 24-hour pressure/precipitation chart with glowing tracker dot, vertical guide line, floating tooltip, and live status bar showing past timestamp, pressure, and rain probability.
- **Visual Editor Options** — Added Tile mode selection to the card style dropdown in all 20 supported languages.

---

## [1.9.81] — 2026-08-30

### Fixed
- **Frontend i18n relative import cache busting** — Added version query parameter `?v=1.9.81` to relative import of `./zambretti-card-i18n.js` to ensure browsers never load a stale cached dictionary without `getVintageLabels`.

---

## [1.9.80] — 2026-08-30

### Fixed
- **Vintage mode rendering fix** — Fixed a `ReferenceError` during card rendering in vintage mode by removing redundant inline style variable reference, resolving `Custom element doesn't exist` in Lovelace.

---

## [1.9.79] — 2026-08-30

### Added
- **Vintage Steampunk / Brass Barometer Dial Mode** — Added a dedicated vintage nautical aneroid barometer view mode to the Lovelace card (`card_style: vintage`):
  - Ornate blued-steel moving needle indicating current sea-level pressure.
  - Gold/brass knurled reference needle indicating 3-hour historical pressure.
  - Sub-dial trend indicator needle showing pressure delta ($\Delta P_{3\text{h}}$) with falling/steady/rising sectors.
  - Authentic Victorian meteorological zones (*Stormy / Rain / Change / Fair / Very Dry*) and dual scale (*hPa* & *mmHg*).
  - Smooth elastic needle physics using CSS transitions.
  - Full localization of vintage dial terminology across 20 languages in `zambretti-card-i18n.js`.
  - Visual editor options for selecting card style (*Modern iOS* vs *Vintage Barometer*) and toggling the trend sub-dial.
- **Sensor Attribute `pressure_3h_ago`** — Exposed `pressure_3h_ago` in `WeatherSensorBase._base_attrs` for instant reference point retrieval without database history lag.

---

## [1.9.78] — 2026-08-22

### Fixed
- **State change event loop warning** — wrapped `async_request_refresh()` in `hass.async_create_task` when pressure sensor changes state, eliminating Python `RuntimeWarning: coroutine was never awaited`.

---

## [1.9.77] — 2026-08-22

### Performance
- **In-Memory Rolling History Buffer** — coordinator now caches pressure history in-memory (`deque`), eliminating 864 daily recorder database queries per station and significantly speeding up update cycles.
- **Database write reduction** — removed redundant `_attr_force_update` on forecast sensors, eliminating ~2,000 idle database state writes daily.
- **Elevation caching** — coordinates-to-elevation results are cached to prevent repeat network queries to external elevation APIs.

### Architecture & Quality Scale
- **`ConfigEntry.runtime_data`** — migrated to typed runtime data (`type ZambrettiConfigEntry`), fully removing legacy `hass.data[DOMAIN]`.
- **Entity translations (`strings.json`)** — added full state translations and names for Zambretti and Sager forecast sensors, enabling native localization across all Home Assistant cards and graphs.
- **Centralized calculations** — all forecast mathematics are calculated once per update in coordinator and stored in `ForecastData`.
- **Diagnostics (`diagnostics.py`)** — added native diagnostic platform support with automatic redaction of sensitive coordinates (Quality Scale Gold).
- **Reconfiguration flow** — added `async_step_reconfigure` in config flow to easily reconfigure sensors from the HA device UI.
- **Sensor category** — marked `LastUpdateSensor` with `EntityCategory.DIAGNOSTIC`.

### Frontend & UX
- **Background tab throttling** — Lovelace card pauses WebSocket history polling and animations when the dashboard tab is hidden (`document.hidden` / `visibilitychange`).
- **Graceful degradation** — improved layout fallback when optional wind, temperature, or humidity sensors are not configured.

### Testing & CI
- **Automated test suite** — added 20 unit tests covering forecasting algorithms, pressure conversions, rolling buffer, diagnostics, and config flow.
- **GitHub Actions CI** — added `.github/workflows/test.yaml` running `ruff` and `pytest` on Python 3.12 and 3.13.

---

## [1.9.76] — 2026-08-08

### Fixed
- **Temperature unit conversion** — added automatic Fahrenheit (°F) and Kelvin (K) to Celsius (°C) conversion in `coordinator.py:_get_temperature()`, resolving overly high temperature readings from Tempest/Imperial weather stations (thanks @bgiuriceo, #12).

---

## [1.9.75] — 2026-08-06

### Fixed
- **Zambretti forecast state calculation** — fixed reference pressure parameter in `weather.py:forecast()`, resolving constant 90% rain probability (thanks @DmitryMikh).
- **Wind bearing attribute** — renamed `native_wind_bearing` to `wind_bearing` on `ZambrettiWeather` entity (thanks @degueins, #11).
- **Wind speed unit conversion & option fallback** — fixed config option loading and added automatic conversion of source sensor units (`km/h`, `mph`, `knots`) to `m/s` (thanks @degueins, #11).
- **Forecast service 500 error** — declared `WeatherEntityFeature` flags and implemented `async_forecast_hourly` / `async_forecast_daily` for `weather.get_forecasts` compatibility (thanks @degueins, #11).

---

## [1.9.74] — 2026-07-30

### Fixed
- **Altitude lookup fallbacks** — added secondary Open-Meteo elevation API fallback and system `hass.config.elevation` fallback when primary Open-Elevation lookup is unavailable.

---

## [1.9.73] — 2026-07-15

### Fixed
- **Last Update missing from Sensors** — removed `diagnostic` entity category so the timestamp sensor appears in the Sensors list (with migration for existing 1.9.72 installs).

---

## [1.9.72] — 2026-07-15

### Added
- **Weather entity platform** — native Home Assistant `weather` entity with current conditions and 6h/12h/24h forecasts for the built-in weather card and automations.
- **Sager wind direction refinement** — forecast now uses wind quadrant (N/E/S/W) to refine the pressure/trend prediction when a wind sensor is configured.
- **Last Update sensor** — timestamp sensor showing when the coordinator last completed a successful update.

---

## [1.9.71] — 2026-07-10

### Added
- **Theme background opacity (Alpha)** — new `theme_alpha` config option (0–100, default 100). When auto theme is enabled, a slider appears in the card editor to adjust the transparency of the background gradient without changing the color palette.

### Changed
- **Refreshed auto theme color palettes** — updated gradients for all weather conditions (sunny, night_clear, partlycloudy, cloudy, rainy, pouring, lightning-rainy, snowy, windy) to a new set of more neutral tones.

---

## [1.9.70] — 2026-07-07

### Changed
- **Translations improved** — all 19 localizations (cs, da, de, es, fr, hu, it, ja, ko, nb, nl, pl, pt, ru, sv, tr, uk, zh-Hans, zh-Hant) fully retranslated from English using DeepL for higher quality and consistency.

---

## [1.9.69] — 2026-07-06

### Fixed
- **Wind direction sensor not visible in config flow** — removed `device_class` filter from the wind direction and wind speed entity selectors. Previously only sensors with `device_class: wind_direction` / `wind_speed` were shown, hiding sensors from weather station integrations that don't assign those device classes. Now any `sensor` domain entity can be selected.

---

## [1.9.63] — 2026-07-01

### Fixed
- **Precip spike on chart** — added IQR outlier filter for precipitation series (same as pressure). Stale high-value entries from earlier in the day no longer cause a spike to 100%.
- **Precip line invisible on light/warm themes** — changed precip line and fill from teal `#80CBC4` to `rgba(255,255,255,0.70)` (white semi-transparent). Now readable on any background color (orange sunny, blue cloudy, dark night).
- **Trend: near-duplicate timestamps** — added 30-minute minimum gap between timeline steps. Entries within 30 min of each other (startup noise after HA restart) are merged into one.

### Changed
- **Section header icons** — replaced unicode emoji (🕐 📈) with inline SVG icons. Renders consistently on all platforms (Windows, Android, iOS, Linux).

---

## [1.9.62] — 2026-07-01

### Fixed
- **Pressure spike on chart** — IQR filter removes outlier pressure readings (e.g. from sea-level correction being toggled).
- **Trend showing times going backward** — reverted to transition-based timeline (honest: shows real state changes).

---

## [1.9.61] — 2026-07-01

### Fixed
- **Trend timeline showing only 1–2 steps** — root cause: HA Recorder only writes Zambretti sensor to history on state change. Added `_attr_force_update = True` to all sensor classes so HA writes every 5-minute coordinator cycle.

### Changed
- Timeline shows all distinct state transitions (deduplicated) instead of artificial 6h-boundary snapshots.

---

## [1.9.57] — 2026-07-01

### Fixed
- **Pressure chart line flat/missing** — pressure is now fetched directly from the raw barometric sensor (e.g. BMP280) whose entity_id is exposed via `pressure_sensor` attribute on the Zambretti sensor. Dense 5-min recorder data replaces the sparse attribute-based approach.

### Added
- `pressure_sensor` attribute added to `ZambrettiSensor.extra_state_attributes` — automatically set to `coordinator.pressure_id` (the sensor chosen at setup time). No user configuration required.

---


### Fixed
- **History chart — pressure line missing** — the WS history request used `minimal_response: true` which strips all entity attributes. Since pressure lives in the `pressure_hpa` attribute of the Zambretti sensor, it was never being read. Changed to `minimal_response: false` so attributes are included.
- **History chart — precipitation line flat** — `PrecipitationProbability` only writes to recorder on state change. If the value was stable all day, only one point was stored and displayed as a flat line. Added forward-fill across the full 24h time bucket array so the line tracks the last known value continuously.
- **Removed unnecessary "Pressure sensor" picker** — pressure is already available in `sensor.zambretti_forecast` attributes; no extra entity is needed.

---

## [1.9.53] — 2026-07-01

### Added
- **Forecast trend timeline** (`show_trend`) — optional horizontal strip showing the last 8 distinct Zambretti forecast states with weather icons and timestamps. Placed between the footer and the history chart. Each step shows the icon, first word of the forecast label, and time. The current state is highlighted. Updates live when the forecast changes without a full card rebuild.

---

## [1.9.52] — 2026-07-01

### Added
- **24h history chart** (`show_history`) — optional SVG line chart embedded directly in the card. Shows pressure (hPa, blue line, left axis) and precipitation probability (%, teal line, right axis) over the last 24 hours. Data is fetched from HA Recorder via WebSocket and cached for 5 minutes. Renders cleanly in both normal and compact modes.

---

## [1.9.51] — 2026-06-30

### Fixed
- **Wind speed unit conversion** — the card no longer assumes the wind sensor always reports in m/s. `formatWind()` now reads the sensor's native `unit_of_measurement` attribute from Home Assistant and converts correctly from any source unit (m/s, km/h, mph) to the chosen display unit. Previously, selecting km/h as the display unit always multiplied the raw value by 3.6 even when the sensor (e.g. Ecowitt via HA integration) was already reporting in km/h, resulting in values ~3.6× too high.

---

## [1.9.11] — 2026-06-21

### Added
- **17 new languages** — German, Spanish, Italian, Polish, Chinese (Simplified & Traditional), Dutch, Portuguese, Ukrainian, Japanese, Korean, Czech, Swedish, Danish, Norwegian, Hungarian, Turkish
- Full translations for config flow, options flow, and all 38 sensor states
- Card language selector expanded to 20 languages with auto-detect from Home Assistant

---

## [1.9.10] — 2026-06-21

### Added
- **Show wind toggle** — enable or disable wind display in the card footer from the visual editor
- **Wind speed entity picker** — when wind display is enabled, HA suggests `wind_speed` sensors via `ha-entity-picker` (optional; falls back to main sensor attribute)
- **GitHub Wiki** — English documentation (installation, configuration, sensors, card, algorithms, troubleshooting, roadmap)

---

## [1.9.8] — 2026-06-21

### Fixed
- **SVG animations no longer jitter** — root cause: `shadowRoot.innerHTML` was rebuilt on every `hass` update (every few seconds in HA), destroying and recreating all SVG `<animate>` elements and restarting them from frame 0. Fixed by splitting render into two paths:
  - **Full render** — only on first load or when the weather condition/theme actually changes
  - **Patch** — all subsequent `hass` updates update only text nodes, precip gauge, and sparkline via targeted DOM mutations, leaving SVG animations completely untouched

---

## [1.9.7] — 2026-06-21

### Fixed
- **Sun animation jitter** — disc and rays are now wrapped in a single `<g>` with one `animateTransform rotate calcMode="linear"`, so the whole icon rotates smoothly without stuttering

### Added
- **Wind speed sensor support** — optional dedicated wind speed sensor (`entity_wind_speed`) selectable in card settings; falls back to the `wind_speed` attribute of the main sensor when not set
- **Wind unit selector** — choose `m/s`, `km/h`, or `mph` in card settings; automatic conversion applied
- **Animated weather icons (full rework)**:
  - ☁️ Cloudy — clouds drift horizontally with `calcMode="linear"` (no jitter)
  - 🌧 Rainy / Pouring — drops rendered as animated `<line>` elements (y1/y2 + opacity), much more realistic
  - ❄️ Snowy — snowflakes fall top-to-bottom with `calcMode="linear"`, staggered timing
  - ⚡ Lightning — double-flash pattern (`1;0.2;1;0.2;1`)
  - 💨 Windy — three sinusoidal wave paths animate in sync with `calcMode="linear"`
  - 🌤 Partly cloudy — sun rotates independently, cloud drifts separately

---

## [1.9.6] — 2026-06-21

### Added
- **🇫🇷 French translation** — full `fr.json` translation contributed by [@gael1980](https://github.com/gael1980); config flow, options flow, and all sensor state labels are now available in French

---

## [1.9.5] — 2026-06-21

### Fixed
- **Conflict when configuring multiple instances** — removed manual `self.entity_id` assignments from all 6 sensor classes; HA now auto-generates entity IDs from unique IDs
- **Pressure watcher subscription leak on unload** — `_stop_pressure_watcher()` is now called in `async_unload_entry` to prevent stale callbacks and memory leaks
- **Dead code in precipitation probability** — humidity `<= 30%` branch was never reached because `<= 40%` was checked first; corrected evaluation order
- **History pressure retrieval** — now searches within a ±15-minute window and picks the nearest state to the target time instead of the oldest state in the range
- **Sea-level warning not reset** — `_sea_level_warning_logged` flag is now cleared when the pressure sensor changes in options
- **Missing `humidity_sensor` in `strings.json`** — added the field to config and options flows so it appears in HA UI for non-English languages
- **Division before guard in sea-level formula** — `factor <= 0` check now protects the exponentiation step as intended

---

## [1.9.4] — 2026-06-16

### Fixed
- **hassfest validation errors** — two issues reported by the HA CI pipeline:
  - Added `lovelace` to `dependencies` in `manifest.json` (required when using the lovelace/frontend card registration)
  - Added `CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)` in `__init__.py` (required when `async_setup` is defined but the integration has no YAML configuration)

---

## [1.9.3] — 2026-06-16

### Fixed
- **Card language setting now translates forecast text** — previously, sensors had `_attr_translation_key` set, which caused HA to translate state values via `translations/en.json` before the card reads them. So `hass.states[...].state` returned already-translated text like `"Settled Fine"` instead of the raw key `"settled_fine"`, making the card unable to look it up in `LABELS_RU`. Removed `_attr_translation_key` from all forecast sensors — they now always return raw keys, and the card handles all translation itself based on the card's language setting.

---

## [1.9.2] — 2026-06-16

### Fixed
- **Sensors stay unavailable after HA restart** — root cause was that HA loads integrations before all sensor states are restored. The coordinator now subscribes to state-change events on the pressure sensor and triggers a refresh the moment it becomes available, instead of waiting up to 5 minutes for the next scheduled poll.

---

## [1.9.1] — 2026-06-16

### Fixed
- **Sensors unavailable after fresh install** — all sensors now show a value immediately after setup, without waiting for pressure history to accumulate. When history is not yet available, delta is treated as 0 (steady trend). Extended forecasts (6h/12h/24h) use the best available history window and scale accordingly.

---

## [1.9.0] — 2026-06-16

### Changed
- **Sunny condition** — warm orange gradient (`#C65A00 → #F2820A → #FFAA33 → #FFD580`) instead of blue, matching iOS Weather app style
- **Card editor** — removed Compact mode toggle (simplified UI)

### Added
- **Auto theme toggle** — new switch in card settings; when enabled (default) the background follows the weather condition automatically; when disabled the user can set a custom background
- **Custom background picker** — color swatch opens a native color picker with live preview; text field accepts any CSS value (`#hex`, `linear-gradient(...)`, etc.)
- **Live preview** — background color updates the card in real time while the picker is open, without closing it (uses `window` custom event bridge across shadow DOM)

---

## [1.7.1] — 2026-06-15

### Fixed
- **Duplicate recorder queries** — all sensors share one `DataUpdateCoordinator` update cycle
- **Entity unique IDs** — based on config entry ID, stable when pressure sensor changes in options
- **History parsing** — handles recorder `State` objects and compressed dict responses
- **Optional sensors** — empty wind/temperature selections are cleared instead of saved as blank strings

### Changed
- Sensors use `CoordinatorEntity` and `_attr_native_value` (modern Home Assistant pattern)
- Wind and temperature selectors filter by `wind_direction` and `temperature` device classes
- Options flow uses the current `config_entry` API

---

## [1.7.0] — 2026-06-15

### Fixed
- **Sager forecast** — now uses pressure trend (3 h) and wind direction when available
- **Pressure units** — automatic conversion to hPa (Pa, inHg, mmHg, etc.)
- **Sea level correction** — skips correction when sensor already reports sea level pressure
- **Unavailable state** — sensors mark themselves unavailable when pressure data is missing
- **Extended forecasts** — extrapolated delta is used consistently for 6h/12h/24h Zambretti forecasts
- **Coordinates (0, 0)** — no longer treated as missing location
- **Duplicate integrations** — config flow aborts if the same pressure sensor is already configured
- **Elevation API** — uses Home Assistant shared aiohttp session instead of creating a new one

### Changed
- Pressure sensor selector in config flow filters by `atmospheric_pressure` device class

---

## [1.4.0] — 2026-06-15

### Added
- **Localization support** — the config flow and options UI now automatically use the language set in your Home Assistant profile. English (`en`) and Russian (`ru`) are fully supported out of the box. Any other language falls back to English.
  - Added `translations/en.json`
  - Added `translations/ru.json`
  - Updated `strings.json` with `abort` messages

### Removed
- **Zambretti Barometer Card** — the built-in Lovelace card has been removed from the integration.
  - Deleted `custom_components/zambretti_sager/zambretti-barometer-card.js`
  - Deleted `www/zambretti-barometer-card.js`
  - Deleted `www/README.md`
  - Removed `async_setup` function and card HTTP serving code from `__init__.py`
  - Removed `frontend` and `http` from `manifest.json` dependencies

### Changed
- `manifest.json` — bumped version to `1.4.0`, cleaned up dependencies
- `README.md` — updated version badge, rewrote changelog section, removed card documentation, added localization section
- `info.md` — updated description to reflect v1.4.0 changes

---

## [1.3.0]

### Added
- Built-in Zambretti Barometer Card (bundled with the integration)
- Automatic card registration via `add_extra_js_url`

---

## [1.2.0]

### Added
- Sea level pressure correction using Open-Elevation API
- Interactive map selector in config flow for location/altitude detection
- Temperature sensor support for precise pressure correction

---

## [1.1.0]

### Added
- Extended forecasts: Zambretti 6h, 12h, 24h sensors
- Precipitation Probability sensor (0–100%)
- Options flow — reconfigure sensors without reinstalling

---

## [1.0.0]

### Added
- Initial release
- Zambretti Forecast sensor (32 states)
- Sager Forecast sensor
- Config flow with pressure and wind sensor selection
