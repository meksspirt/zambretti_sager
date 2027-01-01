# Zambretti & Sager Weather Forecaster

[![hacs_badge](https://img.shields.io/badge/HACS-Custom-orange.svg)](https://github.com/custom-components/hacs)
![Version](https://img.shields.io/badge/version-2.6.1-blue.svg)

A Home Assistant custom integration that provides local weather forecasting using the classic Zambretti and Sager barometric algorithms — no cloud weather API subscription required.

> 📖 Full documentation is available on the [GitHub Wiki](https://github.com/meksspirt/zambretti_sager/wiki) (and in [`wiki/`](wiki/Home.md)).

<p align="center">
  <img src="https://raw.githubusercontent.com/meksspirt/zambretti_sager/main/logo.png" alt="Zambretti & Sager Logo" width="400">
</p>

---

## 🚀 Quick Install

Click the button below to install directly via HACS:

[![Install with HACS](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=meksspirt&repository=zambretti_sager&category=integration)

Or open HACS → **Integrations** → **Custom repositories** → add `https://github.com/meksspirt/zambretti_sager` (category: Integration).

After installation, click here to start setup:

[![Open in Home Assistant](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=zambretti_sager)

---

## Features

<p align="center">
  <img src="https://raw.githubusercontent.com/meksspirt/zambretti_sager/main/card-screenshot.png" alt="Zambretti Weather Card" width="400">
</p>

The integration includes a built-in **Lovelace card** (`Modern`, `Compact Tile`, and `Vintage Aneroid Barometer` styles) with a lazy-loaded visual configuration editor, animated SVG weather icons, night mode, wind compass/Beaufort info, precipitation probability gauge, alert chips, verification/calibration badges, `hass-more-info` dialogs, and an interactive 24-hour pressure/precipitation chart with touch/mouse scrubbing. It is registered automatically under `/zambretti_sager_card/zambretti-weather-card.js` — no manual Lovelace resource setup needed in Storage mode.

- **Zambretti Forecast** — 27 localized states (from the 32-point Zambretti scale plus `stable`) derived from S₂ tide-compensated 3-hour trends, slow-front 6h detection with hysteresis, severe drop storm boost, season, and wind direction (hemisphere-aware)
- **Full Offline 5-Factor Sager Weathercaster** — combines baseline-adjusted pressure zone (5-band refinement), tide-compensated 3h trend, wind quadrant, 6-hour wind evolution (`backing`/`veering`/`steady`/`calm`, SH-inverted), and synthesized sky state (from `rain`, `humidity`, LCL, fog, and optional `cloud_sensor`)
- **Extended Forecasts (`+6h`, `+12h`, `+24h`)** — multi-window rate blending (`12h`/`6h`/regression/`3h`), uniform 15-minute resampled recency-weighted regression, `R²` confidence scaling on all horizons, exponential synoptic decay, deep-anomaly wave exhaustion, and gentle station-baseline reversion
- **Native `weather` Entity** — standard Home Assistant `weather` entity with hourly (`+6h`, `+12h`, `+24h`) and daily (`+24h`) forecasts, per-horizon night detection and precipitation probability, plus low-cloud stratus override (`RH` + `LCL`) for winter inversions
- **Atmospheric, Synoptic & Biometeorological Metrics** — `precipitation_probability` (with rear-of-cyclone wet persistence), `snow_probability`, `fog_probability`, `apparent_temperature` (Wind Chill & Rothfusz Heat Index), `cloud_base` (Espy's LCL), `barometric_stress`, WMO `0–8` pressure tendency, Buys Ballot cyclone bearing, and `applicability_warnings` (`low_latitude` / `high_altitude`)
- **Dynamic Ensemble Consensus** — Zambretti, Sager, and least-squares regression consensus with dynamic weights driven by `sager_completeness`, `model_divergence`, and a 0–100% `forecast_confidence` score (5% step + 4% hysteresis, with mid-latitude/altitude penalties)
- **Scientific Verification Ledger** — stores forecasts every 6 hours and scores them across `+6h`, `+12h`, `+24h` pressure and a 12-hour precipitation window, exposing `forecast_accuracy_24h` (`mae_6h`/`12h`/`24h`, `skill_score_24h`, `rain_accuracy`, `rain_brier_score`, `rain_climatology_rate`, `rain_brier_skill_score`, `rain_roc_auc`, `storm_csi`, `storm_f1`, `morning_accuracy`, `non_morning_accuracy`) and `last_forecast_hit`
- **Closed-Loop 6-Parameter Adaptive Calibration** — self-tunes `adaptive_damping`, `wind_factor`, `seasonal_factor`, `precip_bias` (`±25%`), `precip_scale` (online Brier-loss scaling), and `pressure_bias` strictly from verified pressure and observed weather/rain truth, with `zambretti_sager.reset_calibration`
- **Response Services for Science & HA Assist / LLMs** — `zambretti_sager.export_ledger` (JSON/CSV with full methodological metadata) and `zambretti_sager.get_synoptic_summary` (24h pressure trajectory, WMO tendency, wind evolution, cyclone bearing, and ledger skill metrics)
- **All-Precipitation & Optional Cloud Sensors** — rain/precipitation selector accepts `binary_sensor` and `sensor` entities (binary, string/enum, cumulative, or rate with trace filter `>= 0.2 mm/h` / `>= 0.008 in/h`); optional `cloud_sensor` accepts `%` or daytime `lx`/`lux`/`W/m²`
- **Alert Binary Sensors & Automations** — `pressure_falling_rapidly`, `storm_warning`, `frost_risk`, and `fog_risk` with configurable thresholds, plus device triggers and Home Assistant bus events
- **PDAS Geopotential MSLP & 12h Mean Temperature** — WMO/PDAS standard atmosphere reduction using geopotential height and a rolling 12-hour mean outdoor temperature (`TemperatureHistoryBuffer`), automatic MSLP/QNH detection, Local-First elevation resolution, and automatic migration of legacy `0 m` entries
- **Outage Resilience & Recorder Shielding** — 15-minute sensor outage grace period holding the last valid snapshot during brief dropouts, 25-hour in-memory rolling history buffer with bracketed interpolation, and `_unrecorded_attributes` to prevent database bloat
- **Localization** — **21 locales** supported across Home Assistant config/options flows, entity states, device triggers, services, and the Lovelace card / visual editor

## Installation

### ⚡ One-Click HACS Install

[![Install with HACS](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=meksspirt&repository=zambretti_sager&category=integration)

Then configure:

[![Open in Home Assistant](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=zambretti_sager)

### Manual HACS Installation

1. Open HACS → **Integrations**
2. Click the three dots → **Custom repositories**
3. Add `https://github.com/meksspirt/zambretti_sager` with category **Integration**
4. Click **Download**
5. Restart Home Assistant

### Manual Installation

1. Copy `custom_components/zambretti_sager` to your Home Assistant `custom_components` directory
2. Restart Home Assistant

## Configuration

1. Go to **Settings** → **Devices & Services**
2. Click **Add Integration** and search for **Zambretti and Sager**
3. Complete the setup form:
   - **Pressure Sensor** *(required)* — barometric pressure sensor (`hPa`, `mbar`, `Pa`, `kPa`, `mmHg`, `inHg`, `bar`, `psi`; `device_class: atmospheric_pressure` or `pressure`)
   - **Wind Direction Sensor** *(optional)* — wind bearing in degrees (`0–360°`) or 16-point compass string (`N`, `NNE`, `NW`, etc.)
   - **Wind Speed Sensor** *(optional)* — dedicated wind speed sensor (`m/s`, `km/h`, `mph`, `kn`, `ft/s`; `device_class: wind_speed`)
   - **Temperature Sensor** *(optional)* — outdoor temperature sensor (`°C`, `°F`, `K`) for accurate sea-level pressure reduction, apparent temperature, dew point, cloud base, and snow/frost calculations
   - **Humidity Sensor** *(optional)* — outdoor relative humidity (`%`) to refine precipitation probability, dew point, fog, cloud base, and heat index
   - **Rain / Precipitation Sensor** *(optional)* — any `sensor` or `binary_sensor` reporting precipitation (`on`/`off`, enum/string such as `sensor.openweathermap_precipitation_kind`, cumulative `total`/`total_increasing`, or intensity `mm/h`/`in/h`) for the 12-hour verification window
   - **Cloud / Illuminance Sensor** *(optional)* — cloud coverage (`%`) or daytime illuminance/irradiance (`lx`/`lux`/`W/m²`) used to refine Sager's sky state estimate
   - **Alert Thresholds** *(optional)* — **Rapid Fall Threshold** (default `1.6 hPa/3h`, range `0.3–10.0`), **Storm Precipitation Threshold** (default `75%`, range `30–100`), **Frost Temperature Threshold** (default `2.0 °C`, range `-20.0–10.0`), and **Fog Humidity Threshold** (default `95.0%`, range `70–100`)
   - **Enable Sea Level Pressure Correction** — enable if your barometer reports absolute station pressure above sea level
   - **Location** — select your weather station coordinates on the map (pre-filled from Home Assistant home location)
4. Click **Submit**

You can update sensors, thresholds, or coordinates at any time via **Configure** (Options Flow) or **Reconfigure** on the integration entry. Multiple weather stations can be added (one per unique pressure sensor).

## Entities Created

Each configured station creates **22 sensors** (15 primary + 7 diagnostic), **4 binary sensors**, and **1 weather entity** (**27 entities total**) grouped under a single service device (named after the pressure sensor's `friendly_name`, or `Weather Station`):

### Weather Entity

| Entity | Domain | Values / Unit | Description |
|---|---|---|---|
| **Weather Station** | `weather` | HA condition (`sunny`, `clear-night`, `partlycloudy`, `cloudy`, `rainy`, `snowy`, `snowy-rainy`, `fog`, `lightning-rainy`) + `°C`, `hPa`, `%`, `m/s` | Native Home Assistant weather entity with current temperature, apparent temperature, dew point, humidity, wind, sea-level pressure, low-cloud stratus detection (`RH` + `LCL`), and hourly (`+6h`/`+12h`/`+24h`) + daily (`+24h`) forecasts with per-horizon `is_night` and precipitation probability. |

### Primary Sensors (15)

| Entity | Domain | Values / Unit | Description |
|---|---|---|---|
| **Zambretti Forecast** | `sensor` | `enum` (27 states, e.g. `Settled Fine`, `Changeable, Some Rain`, `Showery, Bright Intervals`, `Rain, Worse Later`) | Current Zambretti weather prediction for the next ~12 hours, with observation, consensus, `tide_adjusted_delta_3h`, `wind_evolution`, `sky_state`, `cyclone_bearing`/`cyclone_direction`, `applicability_warnings`, and `pressure_sensor` attributes. |
| **Sager Forecast** | `sensor` | `enum` (11 states, e.g. `Fair, improving`, `Unsettled, rain likely`) | Offline 5-factor Sager Weathercaster prediction combining baseline-adjusted pressure zone, tide-compensated 3h trend, wind quadrant, 6h wind evolution (`backing`/`veering`), and sky state (exposes `wind_evolution`, `sky_state`, `sager_completeness`). |
| **Zambretti Forecast 6h** | `sensor` | `enum` (27 states) | Extrapolated Zambretti prediction for `+6 hours` (exposes `predicted_pressure_hpa`). |
| **Zambretti Forecast 12h** | `sensor` | `enum` (27 states) | Extrapolated Zambretti prediction for `+12 hours` (exposes `predicted_pressure_hpa`). |
| **Zambretti Forecast 24h** | `sensor` | `enum` (27 states) | Extrapolated Zambretti prediction for `+24 hours` (exposes `predicted_pressure_hpa`). |
| **Sea Level Pressure** | `sensor` | `hPa` (`atmospheric_pressure`) | Station pressure reduced to mean sea level using station elevation and outdoor temperature. |
| **Pressure Trend (3h)** | `sensor` | `hPa` (`pressure`) | Temperature-compensated sea-level pressure change over the last 3 hours (`ΔP_3h`). |
| **Pressure Change (24h)** | `sensor` | `hPa` (`pressure`) | Temperature-compensated sea-level pressure change over the last 24 hours (`ΔP_24h`). |
| **Precipitation Probability** | `sensor` | `0–100 %` | Estimated chance of precipitation over 0–12h from sea-level pressure, 3h trend, humidity, dew-point spread, wind speed, and calibrated `precip_bias`. |
| **Snow Probability** | `sensor` | `0–100 %` | Likelihood that precipitation falls as snow (100% of precip prob at `≤ 1.0 °C`, linear ramp to `0%` at `≥ 3.5 °C`; `Unavailable` if no temperature sensor is configured). |
| **Fog Probability** | `sensor` | `0–100 %` | Fog likelihood from humidity, dew-point spread (`T − T_dew`), wind speed, and nighttime radiative cooling (`Unavailable` if temperature/humidity missing). |
| **Apparent Temperature** | `sensor` | `°C` (`temperature`) | Feels-like temperature using Environment Canada/NOAA Wind Chill (`T ≤ 10 °C`, wind `≥ 4.8 km/h`) or Rothfusz Heat Index (`T ≥ 26.7 °C`, `RH ≥ 40%`); `Unavailable` if no temperature sensor is configured. |
| **Cloud Base (LCL)** | `sensor` | `m` (`distance`) | Estimated cumulus cloud base height (Lifting Condensation Level) via Espy's formula `125 × (T − T_dew)`; `Unavailable` if temperature or humidity is missing. |
| **Barometric Stress** | `sensor` | `0–100 %` | Biometeorological load index combining 3h pressure rate, 24h swing, and regression instability (`1 − R²`). |
| **Forecast Confidence** | `sensor` | `0–100 %` | Data completeness, regression quality (`R²`), model agreement, pressure sample freshness, and physical plausibility score (quantized to 5% with 4% hysteresis). |

### Diagnostic Sensors (7)

| Entity | Domain | Values / Unit | Description |
|---|---|---|---|
| **Station Pressure** | `sensor` | `hPa` (`atmospheric_pressure`) | Raw station pressure as reported by the configured barometer before sea-level reduction. |
| **WMO Pressure Tendency** | `sensor` | `0–8` (WMO code) | WMO code table 0200 tendency characteristic (`0–3`: rising/falling shapes, `4`: steady, `5–8`: falling/rising shapes; exposes `tendency` attribute). |
| **Model Divergence** | `sensor` | `0–100 %` | Spread between Zambretti, Sager, and pressure regression severities (`0%` = full agreement). |
| **Forecast Accuracy (24h)** | `sensor` | `0–100 %` (initially `Unknown`) | Rolling weighted multi-horizon score over up to 60 verified forecasts (`Unknown` during the first 24 hours). Attributes expose `calibration_samples`, `adaptive_damping`, `mae_6h`/`12h`/`24h`, `skill_score_24h`, `rain_accuracy`, `rain_brier_score`, `rain_climatology_rate`, `rain_brier_skill_score`, `rain_roc_auc`, `storm_csi`, `storm_f1`, `morning_accuracy`, and `non_morning_accuracy`. |
| **Last Forecast Hit** | `sensor` | `hit` / `miss` (initially `Unknown`) | Outcome of the most recently verified forecast (`hit` when weighted score `≥ 0.5`; `Unknown` until 24h after setup or calibration reset). |
| **Adaptive Damping** | `sensor` | `0.45–0.85` (default `0.65`) | Self-calibrated extrapolation damping exponent; attributes also report `calibration_samples`, `wind_factor`, `seasonal_factor`, `precip_bias`, `precip_scale`, and `pressure_bias`. Reset via `zambretti_sager.reset_calibration`. |
| **Last Update** | `sensor` | `timestamp` | UTC timestamp of the most recent forecast calculation. |

### Binary Sensors — Alerts (4)

| Entity | Device Class | Trigger Condition |
|---|---|---|
| **Pressure Falling Rapidly** | `problem` | `delta_3h ≤ −falling_rapid_threshold` (default `1.6 hPa/3h`). |
| **Storm Warning** | `safety` | `precip_probability ≥ storm_precip_threshold` (default `75%`) **and** (`delta_3h ≤ −falling_rapid_threshold` or consensus/Zambretti severity `≥ 4`). |
| **Frost Risk** | `cold` | Measured temperature `≤ frost_temp_threshold` (default `2.0 °C`); `Unknown` if no temperature sensor is configured. |
| **Fog Risk** | `problem` | Relative humidity `≥ fog_humidity_threshold` (default `95.0%`) **and** `fog_probability ≥ 50%`; `Unknown` if temperature or humidity sensor is missing. |

## How It Works

### Zambretti Algorithm

Analyzes S₂ tide-compensated sea-level barometric pressure trends (`ΔP_adj`, adjusted for `A(φ) = 1.16 · cos³(φ)` semi-diurnal tides):

- **Falling** (`ΔP_adj ≤ −1.6 hPa`, hysteresis `≤ −1.3 hPa`, or sustained 6h drop `≤ −2.0 hPa` with `R² ≥ 0.5`) — indices `1–9` (with storm boost `+1` at `≤ −3.5` and `+2` at `≤ −5.0 hPa/3h`)
- **Steady** — indices `10–19` (stable/changeable conditions)
- **Rising** (`ΔP_adj ≥ +1.6 hPa`, hysteresis `≥ +1.3 hPa`, or sustained 6h rise `≥ +2.0 hPa` with `R² ≥ 0.5`) — indices `20–32` (improving weather)

Effective pressure is adjusted for hemisphere-aware season (`±1.0 hPa × seasonal_factor`) and wind direction (`±1.5 hPa × wind_factor`), with strict group-level clamping across 27 distinct states.

### Sager Algorithm (Offline 5-Factor Upgrade)

Combines baseline-adjusted pressure zone (`±10 hPa` offset from `station_baseline`, 5-band refinement), tide-compensated 3-hour pressure trend (`±0.7` / `±1.4 hPa`), wind quadrant (Southern Hemisphere inverted), 6-hour wind evolution (`backing` / `veering` / `steady` / `calm` from `WindHistoryBuffer`), and synthesized sky state (from `rain`, `humidity`, LCL, fog, and optional `cloud_sensor`) to produce 11 localized forecasts plus `sager_completeness` (`0.25–1.0`).

### Extended Extrapolations (`+6h`, `+12h`, `+24h`)

Blends multi-window pressure rates (`12h`, `6h`, recency-weighted 15-minute resampled least-squares regression, and `3h`), scales rates by `R²` across all horizons, applies exponential synoptic decay `f(t) = (τ / 3) · (1 − exp(−t / τ))` where `τ = 20 · α`, attenuates runaway rates during deep pressure anomalies, gently reverts toward the station's rolling baseline (without pulling down steady or rising anticyclones), applies calibrated `pressure_bias`, and clamps results to `[950, 1060] hPa`.

### Sea Level Pressure Correction (PDAS / WMO)

When enabled for an absolute barometer (and not bypassed by automatic MSLP/QNH detection), station pressure is reduced to Mean Sea Level Pressure using geopotential height `H = (R_e × h) / (R_e + h)` and the rolling **12-hour mean outdoor temperature** (`TemperatureHistoryBuffer`):

```text
T_0 = T_s + 0.0065 × H
P_0 = P_s × (T_0 / T_s)^5.255877
```

Station altitude `h` is resolved using a Local-First strategy (persisted entry value → Home Assistant elevation if `> 0 m` and coordinates match home within `0.005°` → Open-Elevation API → Open-Meteo API → Home Assistant fallback).

### Dynamic Ensemble Consensus, Confidence & Cyclone Bearing

Zambretti, Sager, and least-squares regression vote on forecast severity (`0–5`) using dynamic weights based on `sager_completeness` (up to `0.45` for Sager when all offline inputs are present), producing `consensus_state`, `sensor.model_divergence`, and `sensor.forecast_confidence` (0–100%, rounded to 5% with 4% hysteresis, penalized outside mid-latitudes `|lat| < 25°` or above `1000 m`). During falling pressure with active wind outside `|lat| < 10°`, Buys Ballot's law estimates the approximate bearing to the low-pressure center (`cyclone_bearing`, `cyclone_direction`).

### Forecast Verification Ledger & Closed-Loop 6-Parameter Calibration

Every six hours the current forecast is saved to `.storage/zambretti_sager.<entry_id>.ledger` (up to 200 records), tagged with `is_morning_solar` (`07:30–10:30` local solar time). Intermediate pressures are captured around `+6h` (`5.0–7.5h`) and `+12h` (`11.0–13.5h`), and precipitation is tracked across a **12-hour window**. At `T+24h`, each forecast is scored using weighted criteria:

- **`+6h` pressure** within `±2.5 hPa` (**30%**)
- **`+12h` pressure** within `±3.5 hPa` (**30%**)
- **`+24h` pressure** within `±4.0–5.0 hPa` (**20%**)
- **12h precipitation** (`precip_probability ≥ 50%` vs observed rain/snow, **20%**)

A forecast counts as a `hit` when its weighted score is `≥ 0.5` (and predicted vs observed state severity stays within 1 step). Alongside `rain_brier_skill_score`, `rain_roc_auc`, `storm_csi`, `storm_f1`, and `morning_accuracy` / `non_morning_accuracy`, once at least `3` verified samples exist the ledger calibrates:

- `adaptive_damping` (`0.45–0.85`, default `0.65`) via weighted RMSE minimization
- `wind_factor` & `seasonal_factor` (`0.25–1.75`, default `1.0`) strictly from observed rain/weather truth
- `precip_bias` (`−25%..+25%`, default `0.0%`) from precipitation hits/misses
- `precip_scale` (`0.55–1.25`, default `1.0`) via online Platt-style Brier-loss minimization
- `pressure_bias` (`−2.0..+2.0 hPa`, default `0.0 hPa`, step `0.1 hPa`) with gentle decay toward `0.0` on accurate forecasts

### Device Triggers, Events & Services

- **Bus events & device triggers**: `zambretti_sager_forecast_changed` (`forecast_changed`), `zambretti_sager_forecast_horizon_changed` (`horizon_changed`), and `zambretti_sager_pressure_drop_alert` (`pressure_drop`).
- **Services**:
  - `zambretti_sager.reset_calibration` — clears ledger records and restores all 6 calibration parameters to defaults.
  - `zambretti_sager.export_ledger` (`SupportsResponse.ONLY`) — exports verification records, skill metrics, and specification metadata as `json` or `csv`.
  - `zambretti_sager.get_synoptic_summary` (`SupportsResponse.ONLY`) — returns a structured JSON synoptic snapshot (24h pressure trajectory, WMO tendency description, wind evolution, cyclone bearing, comfort/atmosphere metrics, forecasts, applicability warnings, and verification summary) ready for Home Assistant Assist / local LLMs.

## Removal

1. Go to **Settings** → **Devices & Services** → **Zambretti and Sager**.
2. Click the three-dot menu next to the station entry and select **Delete**.
   - When the last entry is deleted, the integration automatically removes its registered Lovelace card resource from Home Assistant storage.
3. To uninstall the files completely:
   - **HACS:** Open **HACS** → **Zambretti and Sager** → three-dot menu → **Remove**, then restart Home Assistant.
   - **Manual install:** Delete the `custom_components/zambretti_sager` folder and restart Home Assistant.

## Localization

The setup UI, entity states, device triggers, service descriptions, and Lovelace card + visual editor are available in **21 locales**:

🇬🇧 English (`en`) · 🇩🇪 Deutsch (`de`) · 🇦🇹 Deutsch AT (`de-AT`) · 🇪🇸 Español (`es`) · 🇫🇷 Français (`fr`) · 🇮🇹 Italiano (`it`) · 🇳🇱 Nederlands (`nl`) · 🇵🇱 Polski (`pl`) · 🇵🇹 Português (`pt`) · 🇷🇺 Русский (`ru`) · 🇺🇦 Українська (`uk`) · 🇨🇳 简体中文 (`zh-Hans`) · 🇹🇼 繁體中文 (`zh-Hant`) · 🇯🇵 日本語 (`ja`) · 🇰🇷 한국어 (`ko`) · 🇨🇿 Čeština (`cs`) · 🇸🇪 Svenska (`sv`) · 🇩🇰 Dansk (`da`) · 🇳🇴 Norsk (`nb`) · 🇭🇺 Magyar (`hu`) · 🇹🇷 Türkçe (`tr`)

## Requirements

- Home Assistant `2024.1.0` or newer
- A barometric pressure sensor
- Optional: wind direction, wind speed, outdoor temperature, outdoor humidity, rain/precipitation, and cloud/illuminance sensors

## Troubleshooting

**Entities show `Unavailable` at startup**
Wait until your barometric pressure sensor reports a valid numeric reading — the coordinator subscribes to state changes and updates immediately once the barometer comes online. Once active, a 15-minute outage grace period preserves the last valid snapshot across brief sensor blips.

**`Forecast Accuracy (24h)` or `Last Forecast Hit` shows `Unknown`**
This is expected during the first 24 hours after installation or after running `zambretti_sager.reset_calibration` until the first forecast record matures and is verified.

**Inaccurate forecasts at high altitude**
Enable **Sea Level Pressure Correction**, verify your station coordinates on the map, and configure an outdoor temperature sensor. If your barometer already reports relative/MSLP pressure, keep Sea Level Pressure Correction disabled.

**Upgrading from pre-2.5.0 versions**
Run `zambretti_sager.reset_calibration` once in **Developer Tools → Actions/Services** to clear pre-2.5.0 calibration state, and if you use an external weather integration for precipitation verification, prefer an all-precipitation sensor (such as `sensor.openweathermap_precipitation_kind`) that covers both rain and snow.

## Credits

- **Zambretti Algorithm** — developed by Negretti & Zambra (1915)
- **Sager Algorithm** — developed by meteorologist Raymond M. Sager
- **Integration Author** — Maksym ([@meksspirt](https://github.com/meksspirt))

## License

MIT License — see [LICENSE](LICENSE) for details.

## Support

Found a bug or have a suggestion? [Open an issue](https://github.com/meksspirt/zambretti_sager/issues) on GitHub.
